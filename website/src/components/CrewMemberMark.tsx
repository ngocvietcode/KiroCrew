// The Crew Member mark: the MyIQ robot head (octagonal head, antenna, ears,
// eyes) drawn as an outline and sized and tinted for use as the `/members`
// ("Bot") nav glyph. It is the same robot as the product logo, so the rail's
// bots read as the product's own.
//
// Why this is an ASSET and not a Lucide glyph: the head's chamfered outline is
// the product's mark, which lucide-react does not ship. That is the same gap
// `KiroGhostMark` already fills on this rail, under the `use-lucide-icons`
// BRAND-MARK EXCEPTION (`website/AUTOSDE.yaml`): the art lives in its own `.svg`
// under `src/assets/` and is consumed through a plain URL import (no `<svg>`
// element or path data in any `.tsx`), and it is monochrome, so it is painted as
// a CSS `mask` over `currentColor` via the shared `BrandGlyph` helper rather
// than a fixed-colour `<img>`. That is what lets it follow the rail's active
// (accent) / idle (muted) colour states and every theme's palette.
//
// STROKE WEIGHT: the asset is drawn on a 24×24 viewBox at `stroke-width="2"` —
// Lucide's own geometry contract — so at the rail's `size={16}` it scales to the
// same 1.33px optical stroke as the `size={16}` Lucide glyphs it sits beside.
// `test/CrewMemberMark.test.tsx` pins both numbers in the asset.
import { BrandGlyph } from './BrandIcon'
import crewMemberMarkUrl from '../assets/crew-member-mark.svg'

/**
 * Crew Member brand glyph — the robot head outline.
 *
 * @param size  Box edge in px; the mark is aspect-fit inside it (default 16,
 *              matching the `size={16}` Lucide glyphs in the nav rail).
 */
export function CrewMemberMark({ size = 16, className = 'inline-block shrink-0' }: { size?: number; className?: string }) {
  return <BrandGlyph url={crewMemberMarkUrl} size={size} className={className} testId="crew-member-mark" />
}
