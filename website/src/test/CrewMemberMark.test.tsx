/**
 * The Crew Member brand mark (`components/CrewMemberMark.tsx`) and its use as
 * the `/members` nav icon.
 *
 * Three things are pinned here:
 * - the mark paints its asset as a CSS mask over `currentColor`, which is what
 *   lets it follow the rail's active (accent) / idle colour states instead of
 *   being a fixed-colour <img>;
 * - the `members` built-in surface renders that mark rather than a Lucide glyph
 *   (regression guard for the icon swap);
 * - the ASSET's stroke geometry matches Lucide's, so the glyph does not sit
 *   heavier or lighter than the neighbours it shares the rail with. Nothing
 *   else in the build can catch that — a wrong stroke width renders perfectly
 *   happily, just visibly off — so it is asserted against the art itself.
 */
import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import { renderToStaticMarkup } from 'react-dom/server'
import { readFileSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { ReactElement } from 'react'
import { CrewMemberMark } from '../components/CrewMemberMark'
import '../surfaces/builtins'
import { getBuiltinSurface } from '../surfaces/registry'

const ASSET = join(dirname(fileURLToPath(import.meta.url)), '..', 'assets', 'crew-member-mark.svg')

describe('CrewMemberMark', () => {
  // The mask contract must be asserted against React's OWN style serialization,
  // not the test DOM: jsdom's `cssstyle` does not implement the `mask-*`
  // longhands, so React's CSSOM assignment is silently dropped and neither
  // `el.style` nor the serialized `style` attribute carries them under jsdom.
  const maskStyle = () => {
    const html = renderToStaticMarkup(<CrewMemberMark />)
    return /style="([^"]*)"/.exec(html)?.[1] ?? ''
  }

  it('paints the mark asset as a mask over currentColor', () => {
    const { getByTestId } = render(<CrewMemberMark />)
    // currentColor is what makes the glyph inherit the nav row's text colour.
    expect(getByTestId('crew-member-mark').style.backgroundColor).toBe('currentcolor')
    const style = maskStyle()
    expect(style).toContain('data:image/svg+xml') // the mark asset is the mask source
    expect(style).toContain('mask-size:contain')
  })

  it('quotes the mask URL', () => {
    // Regression guard: the bundler inlines the SVG as a `data:image/svg+xml,…`
    // URI whose attributes are single-quoted. An UNQUOTED css `url(…)` token
    // cannot contain quotes, so the browser drops the declaration and the glyph
    // paints as a solid `currentColor` square. React serializes `"` as `&quot;`.
    expect(maskStyle()).toMatch(/mask-image:url\(&quot;/)
  })

  it('is decorative (hidden from the accessibility tree)', () => {
    const { getByTestId } = render(<CrewMemberMark />)
    expect(getByTestId('crew-member-mark').getAttribute('aria-hidden')).toBe('true')
  })

  it('sizes the box from the size prop', () => {
    const { getByTestId } = render(<CrewMemberMark size={24} />)
    const el = getByTestId('crew-member-mark')
    expect(el.style.width).toBe('24px')
    expect(el.style.height).toBe('24px')
  })
})

describe('crew-member-mark.svg line weight', () => {
  const svg = readFileSync(ASSET, 'utf8')

  // Lucide's contract: every glyph is drawn on a 24×24 viewBox and stroked at
  // width 2, so `size={16}` renders a 1.33px stroke. This asset is masked at
  // `mask-size:contain` into the same 16px box, so it lands on that identical
  // 1.33px ONLY while both numbers agree with Lucide's. A SQUARE viewBox is
  // load-bearing for that: `contain` letterboxes a non-square one (which is why
  // the ghost mark's 805×1030 art reads slightly lighter), scaling the stroke by
  // something other than 16/24.
  it('is drawn on a square 24x24 viewBox, like every Lucide glyph', () => {
    expect(svg).toMatch(/viewBox="0 0 24 24"/)
  })

  it('strokes the robot at Lucide width 2 on the root, with no per-path override', () => {
    // The weight lives on the ROOT and is inherited by every path, so the glyph
    // lands on the same 1.33px optical stroke as the size={16} Lucide neighbours.
    expect(/<svg[^>]*stroke-width="2"/.test(svg)).toBe(true)
    expect(svg).not.toMatch(/<(path|circle)[^>]*stroke-width=/)
  })

  it('draws every part hollow, as an outline', () => {
    // Nothing is filled: under the mask the strokes paint as currentColor, so
    // the mark follows the rail's active/idle colour and every theme.
    expect(svg).toMatch(/<svg[^>]*fill="none"/)
    expect(svg).not.toMatch(/<(path|circle)[^>]*fill=/)
  })

  it('rounds its joins and caps, like every Lucide glyph', () => {
    expect(svg).toMatch(/stroke-linecap="round"/)
    expect(svg).toMatch(/stroke-linejoin="round"/)
  })

  it('carries no width/height, so the mask box governs its size', () => {
    // An intrinsic width/height would fight `mask-size:contain` and pin the art
    // to 24px regardless of the `size` prop.
    expect(svg).not.toMatch(/<svg[^>]*\swidth=/)
    expect(svg).not.toMatch(/<svg[^>]*\sheight=/)
  })
})

describe('Crew Members nav icon', () => {
  it('uses the Crew Member mark', () => {
    const surface = getBuiltinSurface('members')
    expect(surface?.label).toBe('Bots')
    expect((surface?.icon as ReactElement).type).toBe(CrewMemberMark)
  })
})
