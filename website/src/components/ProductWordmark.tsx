import { PRODUCT_NAME, PRODUCT_WORDMARK_ACCENT_FROM } from '../brand'

/**
 * The product's two-tone wordmark: the name up to PRODUCT_WORDMARK_ACCENT_FROM
 * in the strong text colour, the rest in the accent. Size and spacing come from
 * `className`, so the nav rail and the About panel render the same mark at their
 * own scale.
 */
export function ProductWordmark({ className = '' }: { className?: string }) {
  return (
    <span aria-label={PRODUCT_NAME} className={`inline-flex items-baseline whitespace-pre ${className}`}>
      <span aria-hidden="true" className="text-text-strong">{PRODUCT_NAME.slice(0, PRODUCT_WORDMARK_ACCENT_FROM)}</span>
      <span aria-hidden="true" className="text-accent">{PRODUCT_NAME.slice(PRODUCT_WORDMARK_ACCENT_FROM)}</span>
    </span>
  )
}
