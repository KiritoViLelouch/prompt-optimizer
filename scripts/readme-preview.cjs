/* Render and check both homepages on a loopback-only server. See docs/README-AUDIT.md. */
const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')
const fs = require('node:fs/promises')
const http = require('node:http')
const path = require('node:path')
const { marked } = require('marked')
const GithubSlugger = require('github-slugger').default
const { chromium } = require('playwright')

const root = path.resolve(__dirname, '..')
const output = path.resolve(process.argv[2])
const baseline = process.argv[3]
const githubHtml = process.env.README_GITHUB_HTML_DIR
const homepages = { '/README.md': 'en', '/README.zh-CN.md': 'zh' }
const styles = {
  dark: require.resolve('github-markdown-css/github-markdown-dark.css'),
  light: require.resolve('github-markdown-css/github-markdown-light.css'),
}
const mermaid = require.resolve('mermaid/dist/mermaid.min.js')

function documentHtml(fragment, language, theme) {
  return `<!doctype html>
<html lang="${language === 'zh' ? 'zh-CN' : 'en'}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prompt Optimizer README</title>
<link rel="stylesheet" href="/_styles/${theme}.css">
<style>
  html, body { margin: 0; background: ${theme === 'dark' ? '#0d1117' : '#fff'}; }
  article.markdown-body { box-sizing: border-box; margin: 0 auto; max-width: 930px; padding: 32px; }
  .markdown-body picture img { display: block; margin: 0 auto; }
  .markdown-body div[align="center"] picture { display: block; margin-bottom: 16px; }
  .markdown-body div[align="center"] picture + h1 { margin-top: 0; padding-bottom: 0; }
  .markdown-body .diagram { display: block; max-width: 100%; text-align: center; margin-bottom: 16px; }
  @media (max-width: 560px) { article.markdown-body { padding: 16px; } }
</style>
<article class="markdown-body">${fragment}</article>
</html>`
}

async function respond(request, response) {
  const url = new URL(request.url, 'http://localhost')
  const route = decodeURIComponent(url.pathname)
  const theme = url.searchParams.get('theme') === 'dark' ? 'dark' : 'light'
  if (route.startsWith('/_styles/')) {
    const color = path.basename(route, '.css')
    if (!(color in styles)) throw new Error('Unknown theme')
    response.setHeader('Content-Type', 'text/css')
    response.end(await fs.readFile(styles[color]))
    return
  }
  if (route === '/_mermaid.js') {
    response.setHeader('Content-Type', 'text/javascript')
    response.end(await fs.readFile(mermaid))
    return
  }
  const file = path.resolve(root, '.' + route)
  assert(file.startsWith(root + path.sep))
  assert(!route.split('/').some(segment => segment.startsWith('.')), 'Hidden path')
  if (route.endsWith('.md')) {
    const old = route === '/_baseline.md'
    const language = old ? 'zh' : homepages[route] || 'en'
    let fragment
    if (githubHtml && (old || homepages[route])) {
      fragment = await fs.readFile(path.join(githubHtml, old ? 'old.html' : language + '.html'), 'utf8')
    } else {
      const markdown = old ?
        execFileSync('git', ['show', `${baseline}:README.md`], { cwd: root, encoding: 'utf8' }) :
        await fs.readFile(file, 'utf8')
      fragment = marked.parse(markdown, { gfm: true })
    }
    response.setHeader('Content-Type', 'text/html; charset=utf-8')
    response.end(documentHtml(fragment, language, theme))
    return
  }
  const type = { '.svg': 'image/svg+xml', '.png': 'image/png' }[path.extname(file)]
  response.setHeader('Content-Type', type || 'text/plain; charset=utf-8')
  response.end(await fs.readFile(file))
}

async function render(page, address, route, theme, old = false) {
  await page.emulateMedia({ colorScheme: theme })
  await page.goto(`${address}${route}?theme=${theme}`, { waitUntil: 'load' })
  await page.evaluate(slugs => {
    const headings = document.querySelectorAll('article :is(h1,h2,h3,h4,h5,h6)')
    headings.forEach((heading, index) => { heading.id = slugs[index] })
  }, await page.locator('article :is(h1,h2,h3,h4,h5,h6)').allTextContents()
    .then(headings => {
      const slugger = new GithubSlugger()
      return headings.map(heading => slugger.slug(heading.trim()))
    }))
  if (!old) {
    await page.addScriptTag({ url: address + '/_mermaid.js' })
    await page.evaluate(async theme => {
      const diagram = document.querySelector('section[data-type="mermaid"]') ||
        document.querySelector('code.language-mermaid')?.parentElement
      if (!diagram) throw new Error('Mermaid block missing')
      const source = diagram.querySelector('pre[lang="mermaid"]')?.textContent || diagram.textContent
      window.mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        theme: theme === 'dark' ? 'dark' : 'default',
        fontFamily: 'system-ui, sans-serif',
      })
      await window.mermaid.parse(source)
      const { svg } = await window.mermaid.render('readme-flow', source)
      const replacement = document.createElement('div')
      replacement.className = 'diagram'
      replacement.innerHTML = svg
      diagram.replaceWith(replacement)
      await document.fonts.ready
    }, theme)
  }
}

async function checkLinks(page, address, route, docs) {
  const response = await page.goto(address + route)
  assert(response.ok(), route)
  const { targets, headings } = await page.evaluate(() => ({
    targets: [...document.querySelectorAll('article a[href], article img[src], article source[srcset]')]
      .map(node => node.getAttribute('href') || node.getAttribute('src') || node.getAttribute('srcset')),
    headings: [...document.querySelectorAll('article :is(h1,h2,h3,h4,h5,h6)')].map(node => node.textContent.trim()),
  }))
  docs.set(route, { targets, headings })
}

async function checkReferences(page, address) {
  const checked = new Map()
  const paths = ['/README.md', '/README.zh-CN.md', ...[
    'ARCHITECTURE', 'MODELS-AND-QUOTA', 'RUNBOOK', 'README-AUDIT', 'README-DESIGN', 'OUTPUT-STYLE',
  ].map(name => `/docs/${name}.md`)]
  for (const route of paths) await checkLinks(page, address, route, checked)
  let count = 0
  for (const route of paths) {
    for (const reference of checked.get(route).targets) {
      const url = new URL(reference, address + route)
      if (url.origin !== address) {
        console.log('External link to verify separately:', url.href)
        continue
      }
      const file = path.resolve(root, '.' + decodeURIComponent(url.pathname))
      assert(file.startsWith(root + path.sep) && (await fs.stat(file)).isFile(), reference)
      if (url.hash) {
        if (!checked.has(url.pathname)) await checkLinks(page, address, url.pathname, checked)
        const slugger = new GithubSlugger()
        const slugs = checked.get(url.pathname).headings.map(heading => slugger.slug(heading))
        assert(slugs.includes(decodeURIComponent(url.hash.slice(1))), `Missing anchor: ${route} → ${reference}`)
      }
      count++
    }
  }
  console.log(`PASS ${count} relative link, anchor and image references`)
}

async function checkSvgBounds(page, address) {
  const names = (await fs.readdir(path.join(root, 'assets/readme'), { recursive: true })).filter(file => file.endsWith('.svg'))
  for (const name of names) {
    await page.goto(`${address}/assets/readme/${name}`)
    const cut = await page.evaluate(async () => {
      await document.fonts.ready
      assertSvgRoot()
      const { width, height } = document.documentElement.viewBox.baseVal
      return [...document.querySelectorAll('text')].filter(text => {
        const box = text.getBBox()
        return box.x < 0 || box.y < 0 || box.x + box.width > width || box.y + box.height > height
      }).map(node => node.textContent)
      function assertSvgRoot() {
        if (document.documentElement.localName !== 'svg') throw new Error('Invalid SVG')
      }
    })
    assert.deepEqual(cut, [], name)
  }
  console.log(`PASS ${names.length} SVG roots and text bounds`)
}

async function capture(page, address, route, language, theme, width) {
  const mobile = width <= 560
  const name = `${language}-${width}-${theme}`
  await page.setViewportSize({ width, height: mobile ? 900 : 1040 })
  await render(page, address, route, theme)
  const result = await page.evaluate(() => ({
    images: [...document.images].map(img => ({
      path: new URL(img.currentSrc || img.src).pathname,
      loaded: img.complete && img.naturalWidth > 0,
    })),
    badgeRows: [...document.querySelectorAll('img[src*="/badge-"]')]
      .map(img => img.getBoundingClientRect().top),
    over: document.documentElement.scrollWidth > innerWidth,
    featureOver: [...document.querySelectorAll('table:first-of-type td')].some(td => td.scrollWidth > td.clientWidth + 1),
    diagram: Boolean(document.querySelector('.diagram svg')),
  }))
  assert(result.images.length >= 8 && result.images.every(img => img.loaded), name + ' images')
  assert(result.images.some(img => img.path.endsWith(`banner-${theme}.svg`)), name + ' banner')
  assert(result.images.some(img => img.path.endsWith(mobile ? 'workflow-compact.svg' : 'workflow.svg')), name + ' workflow')
  assert.equal(result.badgeRows.length, 2, name + ' badge groups')
  const separateRows = result.badgeRows[1] - result.badgeRows[0] > 15
  assert.equal(separateRows, width < 430, name + ' badge wrapping')
  assert(!result.over && !result.featureOver && result.diagram, name + ' layout')
  const links = page.locator('article div[align="center"] a[href^="#"]')
  for (const link of await links.all()) {
    await link.click()
    const hash = decodeURIComponent(new URL(page.url()).hash)
    assert.equal(hash, decodeURIComponent(await link.getAttribute('href')), name + ' nav link')
    assert(await page.evaluate(hash => {
      const bounds = document.getElementById(hash.slice(1)).getBoundingClientRect()
      return bounds.top >= -2 && bounds.top < innerHeight
    }, hash), name + ' nav target')
  }
  await page.evaluate(() => window.scrollTo(0, 0))
  if (width !== 320) await page.screenshot({ path: path.join(output, name + '.png'), fullPage: true })
  console.log('PASS', name, 'images, navigation, Mermaid, no page/feature overflow')
}

async function main() {
  await fs.mkdir(output, { recursive: true })
  const server = http.createServer((request, response) => {
    respond(request, response).catch(() => {
      response.writeHead(404).end('Unavailable')
    })
  })
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  const address = `http://127.0.0.1:${server.address().port}`
  let browser
  try {
    browser = await chromium.launch({
      executablePath: process.env.README_CHROMIUM || undefined,
      args: ['--no-sandbox'],
    })
    const page = await browser.newPage({ deviceScaleFactor: 1 })
    await page.route('**/*', route => route.request().url().startsWith(address + '/') ?
      route.continue() : route.abort())
    await checkReferences(page, address)
    await checkSvgBounds(page, address)
    for (const [route, language] of Object.entries(homepages)) {
      for (const width of [1366, 390, 320]) {
        for (const theme of ['light', 'dark']) await capture(page, address, route, language, theme, width)
      }
    }
    if (baseline) {
      for (const width of [1366, 390]) {
        await page.setViewportSize({ width, height: width === 390 ? 900 : 1040 })
        await render(page, address, '/_baseline.md', 'light', true)
        await page.screenshot({ path: path.join(output, `old-${width}-light.png`) })
      }
    }
  } finally {
    await browser?.close()
    server.close()
  }
}

main().catch(error => {
  console.error(error)
  process.exitCode = 1
})
