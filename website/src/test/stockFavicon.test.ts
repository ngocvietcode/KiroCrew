/**
 * The stock tab icon (`lib/stockFavicon.ts`): the robot mark on the theme
 * accent, so the favicon follows a theme switch like the rail logo does.
 */
import { describe, it, expect } from 'vitest'
import { stockFavicon } from '../lib/stockFavicon'

const decode = (uri: string): string => {
  expect(uri.startsWith('data:image/svg+xml,')).toBe(true)
  return decodeURIComponent(uri.slice('data:image/svg+xml,'.length))
}

describe('stockFavicon', () => {
  it('paints the tile in the accent and the mark in the accent foreground', () => {
    const svg = decode(stockFavicon('#008542', '#ffffff'))
    expect(svg).toContain('<rect width="32" height="32" rx="7" fill="#008542"/>')
    expect(svg).toContain('fill="#ffffff"')
    // No colour of the asset's own survives: every mark shape takes the ink.
    expect(svg).not.toContain('#000000')
  })

  it('draws the robot mark asset, eyes cut out of the head', () => {
    const svg = decode(stockFavicon('#7c3aed', '#fff'))
    expect(svg).toContain('viewBox="10 9 100 100"')
    expect(svg).toContain('fill-rule="evenodd"')
  })

  it('changes with the accent, so a theme switch changes the icon', () => {
    expect(stockFavicon('#008542', '#fff')).not.toBe(stockFavicon('#7c3aed', '#fff'))
  })

  it('falls back to neutral colours when a theme token is empty', () => {
    const svg = decode(stockFavicon('', ''))
    expect(svg).toContain('fill="#888"')
    expect(svg).toContain('fill="#fff"')
  })
})
