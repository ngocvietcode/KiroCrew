#!/usr/bin/env node
/**
 * Renders the MyIQ brand masters in this folder into every icon file the MyIQ
 * edition ships, so all sizes come from one vector source:
 *
 *   node editions/myiq/brand/export-icons.mjs
 *
 *   icon.svg          app icon (orange tile, solid robot head)
 *   icon-nightly.svg  the same head on the nightly build's navy tile
 *   tray.svg          macOS menu-bar template (black silhouette, alpha only)
 *   mascot.svg        the rounded "friendly" head for in-product illustration;
 *                     a master only, nothing is exported from it yet
 *
 * Raster output goes under ../desktop/assets, which brand.mjs copies over the
 * upstream icons for the length of a MyIQ build; the vector logo goes to
 * website/src/assets and website/public as myiq-logo.svg.
 *
 * Rendering uses the Chromium that website/'s Playwright already installs, so
 * it runs on Windows, Linux and macOS alike. The .icns is written here rather
 * than by packaging/make-icns.sh (macOS only): its 16/32pt slots carry the
 * ARGB run-length payload iconutil writes, never PNG, which is what
 * test/test_desktop_icns_assets.py checks.
 */
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.resolve(HERE, '../../..')
const ASSETS = path.resolve(HERE, '../desktop/assets')
const require = createRequire(path.join(ROOT, 'website/package.json'))
const { chromium } = require('playwright')

const ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
const BUILD_ICON_SIZES = [16, 32, 48, 64, 128, 256, 512]
/** [slot, pixel size, payload] in the order iconutil writes them. */
const ICNS_SLOTS = [
  ['ic12', 64, 'png'],
  ['ic07', 128, 'png'],
  ['ic13', 256, 'png'],
  ['ic08', 256, 'png'],
  ['ic04', 16, 'argb'],
  ['ic14', 512, 'png'],
  ['ic09', 512, 'png'],
  ['ic05', 32, 'argb'],
  ['ic10', 1024, 'png'],
  ['ic11', 32, 'png'],
]

const svgSource = (name) => fs.readFileSync(path.join(HERE, name), 'utf8')

async function makeRenderer(page) {
  const cache = new Map()
  return async (svg, size) => {
    const key = `${svg.length}:${svg}:${size}`
    if (cache.has(key)) return cache.get(key)
    const out = await page.evaluate(
      async ({ svg, size }) => {
        const img = new Image()
        img.src = 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(svg)))
        await img.decode()
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = size
        const ctx = canvas.getContext('2d')
        ctx.imageSmoothingQuality = 'high'
        ctx.drawImage(img, 0, 0, size, size)
        const rgba = ctx.getImageData(0, 0, size, size).data
        let bin = ''
        for (let i = 0; i < rgba.length; i += 0x8000) {
          bin += String.fromCharCode.apply(null, rgba.subarray(i, i + 0x8000))
        }
        return { png: canvas.toDataURL('image/png').split(',')[1], rgba: btoa(bin) }
      },
      { svg, size },
    )
    const result = { png: Buffer.from(out.png, 'base64'), rgba: Buffer.from(out.rgba, 'base64') }
    cache.set(key, result)
    return result
  }
}

/** One .ico holding a PNG image per size (read by Windows Vista and later). */
function buildIco(images) {
  const header = Buffer.alloc(6)
  header.writeUInt16LE(0, 0)
  header.writeUInt16LE(1, 2)
  header.writeUInt16LE(images.length, 4)
  const entries = []
  let offset = 6 + 16 * images.length
  for (const { size, png } of images) {
    const e = Buffer.alloc(16)
    e.writeUInt8(size >= 256 ? 0 : size, 0)
    e.writeUInt8(size >= 256 ? 0 : size, 1)
    e.writeUInt16LE(1, 4)
    e.writeUInt16LE(32, 6)
    e.writeUInt32LE(png.length, 8)
    e.writeUInt32LE(offset, 12)
    entries.push(e)
    offset += png.length
  }
  return Buffer.concat([header, ...entries, ...images.map((i) => i.png)])
}

/** The icns run-length code: 0x00-0x7F copies n+1 bytes, 0x80-0xFF repeats one byte n-125 times. */
function icnsRle(channel) {
  const out = []
  let i = 0
  while (i < channel.length) {
    let run = 1
    while (i + run < channel.length && run < 130 && channel[i + run] === channel[i]) run++
    if (run >= 3) {
      out.push(run + 125, channel[i])
      i += run
      continue
    }
    const start = i
    while (i < channel.length && i - start < 128) {
      if (i + 2 < channel.length && channel[i] === channel[i + 1] && channel[i] === channel[i + 2]) break
      i++
    }
    out.push(i - start - 1, ...channel.subarray(start, i))
  }
  return Buffer.from(out)
}

function argbPayload(rgba) {
  const n = rgba.length / 4
  const planes = [3, 0, 1, 2].map((c) => {
    const plane = Buffer.alloc(n)
    for (let p = 0; p < n; p++) plane[p] = rgba[p * 4 + c]
    return icnsRle(plane)
  })
  return Buffer.concat([Buffer.from('ARGB'), ...planes])
}

async function buildIcns(render, svg) {
  const chunks = []
  for (const [slot, size, kind] of ICNS_SLOTS) {
    const { png, rgba } = await render(svg, size)
    const body = kind === 'argb' ? argbPayload(rgba) : png
    const head = Buffer.alloc(8)
    head.write(slot, 0, 'ascii')
    head.writeUInt32BE(body.length + 8, 4)
    chunks.push(head, body)
  }
  const total = 8 + chunks.reduce((s, c) => s + c.length, 0)
  const head = Buffer.alloc(8)
  head.write('icns', 0, 'ascii')
  head.writeUInt32BE(total, 4)
  return Buffer.concat([head, ...chunks])
}

function write(target, bytes) {
  fs.mkdirSync(path.dirname(target), { recursive: true })
  fs.writeFileSync(target, bytes)
  console.log(`wrote ${path.relative(ROOT, target).split(path.sep).join('/')}`)
}

/** Playwright's own Chromium, else an installed Edge or Chrome. */
async function launchBrowser() {
  let firstError
  for (const options of [{}, { channel: 'msedge' }, { channel: 'chrome' }]) {
    try {
      return await chromium.launch(options)
    } catch (err) {
      firstError ??= err
    }
  }
  throw firstError
}

async function main() {
  const browser = await launchBrowser()
  try {
    const page = await browser.newPage()
    await page.setContent('<!doctype html><html><body></body></html>')
    const render = await makeRenderer(page)
    const icon = svgSource('icon.svg')
    const nightly = svgSource('icon-nightly.svg')
    const tray = svgSource('tray.svg')
    const at = (rel) => path.join(ASSETS, rel)
    const png = async (svg, size) => (await render(svg, size)).png

    write(at('src/kiro_crew/static/kirocrew-logo.png'), await png(icon, 512))
    write(at('src/kiro_crew/static/kirocrew-logo-nightly.png'), await png(nightly, 512))
    write(at('website/public/icon-192.png'), await png(icon, 192))
    write(at('website/public/icon-512.png'), await png(icon, 512))
    for (const size of BUILD_ICON_SIZES) {
      write(at(`website/electron/build/icons/${size}x${size}.png`), await png(icon, size))
    }
    for (const [svg, base] of [
      [icon, 'icon'],
      [nightly, 'icon-nightly'],
    ]) {
      write(at(`website/electron/${base}.png`), await png(svg, 512))
      const images = []
      for (const size of ICO_SIZES) images.push({ size, png: await png(svg, size) })
      write(at(`website/electron/${base}.ico`), buildIco(images))
      write(at(`website/electron/${base}.icns`), await buildIcns(render, svg))
    }
    write(at('website/electron/trayTemplate.png'), await png(tray, 18))
    write(at('website/electron/trayTemplate@2x.png'), await png(tray, 36))

    const logo = icon.replace('width="1024" height="1024"', 'width="512" height="512"')
    write(path.join(ROOT, 'website/src/assets/myiq-logo.svg'), logo)
    write(path.join(ROOT, 'website/public/myiq-logo.svg'), logo)
  } finally {
    await browser.close()
  }
}

await main()
