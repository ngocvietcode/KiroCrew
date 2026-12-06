import robotMarkSvg from '../assets/myiq-robot-mark.svg?raw'

/** The mark's own drawing area, read from the asset so the two cannot drift. */
const MARK_VIEWBOX = /viewBox="([^"]+)"/.exec(robotMarkSvg)?.[1] ?? '0 0 120 120'
/** The mark's shapes, without its root element. */
const MARK_BODY = robotMarkSvg.replace(/^\s*<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '')

/**
 * The stock tab icon in the active theme's colours: the robot mark (the same
 * asset the rail logo masks) in `ink` on an `accent` tile, as a data URI. The
 * mark's eyes are cut out, so the tile shows through them.
 */
export function stockFavicon(accent: string, ink: string): string {
  const fg = ink || '#fff'
  // The asset's root carries its fill, so the nested root here sets it again.
  const body = MARK_BODY.split('#000000').join(fg)
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    + `<rect width="32" height="32" rx="7" fill="${accent || '#888'}"/>`
    + `<svg x="5" y="5" width="22" height="22" viewBox="${MARK_VIEWBOX}" fill="${fg}">${body}</svg>`
    + '</svg>'
  return `data:image/svg+xml,${encodeURIComponent(svg)}`
}
