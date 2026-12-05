/**
 * This build's product name, the one place the dashboard spells it.
 *
 * Display only: identifiers keep their own spelling (the `myiq` backend id,
 * theme id and edition directory, the `kirocrew` default template, the data
 * home), so renaming the product is an edit here plus the static files the
 * browser reads before any script runs (`index.html`, `public/manifest.json`)
 * and the desktop shell's `electron/package.json`.
 */
export const PRODUCT_NAME = 'MyIQ'

/** Where the wordmark's accent starts in PRODUCT_NAME: "My" plain, "IQ" accented. */
export const PRODUCT_WORDMARK_ACCENT_FROM = 2

/** How the built-in default agent template (spec name `kirocrew`) is shown. */
export const DEFAULT_AGENT_LABEL = 'myiq'
