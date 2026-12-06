import { BrandGlyph } from '../components/BrandIcon'
import robotMarkUrl from '../assets/myiq-robot-mark.svg'

/** The avatar the gateway reports when no theme, edition or operator supplied
 *  one (`/api/branding`'s default, served from `kirocrew-logo.png`). */
export const STOCK_LOGO = '/logo.png'

/** Whether `avatar` is the stock product logo rather than a custom image. */
export const isStockLogo = (avatar: string): boolean => avatar === STOCK_LOGO

/**
 * The stock product logo drawn in the active theme's colours: the robot mark
 * painted in `--accent-fg` on an `--accent` tile, so the rail and top-bar logo
 * follow a theme switch instead of keeping the fixed colours of the PNG app
 * icon. The mark's eyes are cut out, so the tile shows through them.
 *
 * `boxClass` is the caller's box size (and any hover classes), `glyphSize` the
 * mark's edge in px inside it.
 */
export function StockLogoTile({ boxClass, glyphSize }: { boxClass: string; glyphSize: number }) {
  return (
    <span
      data-testid="stock-logo-tile"
      aria-hidden="true"
      className={`${boxClass} rounded-md shrink-0 flex items-center justify-center bg-accent text-accent-fg`}
    >
      <BrandGlyph url={robotMarkUrl} size={glyphSize} />
    </span>
  )
}
