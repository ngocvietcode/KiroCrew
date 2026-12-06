interface KiroGhostProps {
  size?: number
  className?: string
}

/**
 * The MyIQ mascot: the rounded robot head shown on welcome, new-session and
 * onboarding screens. It is painted from the active theme's tokens, so it
 * follows a theme switch like the rail logo: the head and antenna in
 * `--accent`, the eyes and mouth in `--accent-fg` (the theme's own legible ink
 * on its accent), the eye glints in `--accent` again, and the cheeks as a
 * translucent wash of `--accent-fg`.
 */
export function KiroGhost({ size = 40, className = '' }: KiroGhostProps) {
  return (
    <svg width={size} height={size} viewBox="12 10 96 96" fill="none" className={className}>
      <path d="M60 38 Q60 28 66 22" stroke="var(--accent)" strokeWidth="5" strokeLinecap="round" />
      <circle cx="68" cy="19" r="5" fill="var(--accent)" />
      <rect x="20" y="38" width="80" height="58" rx="22" fill="var(--accent)" />
      <circle cx="45" cy="64" r="9" fill="var(--accent-fg)" />
      <circle cx="75" cy="64" r="9" fill="var(--accent-fg)" />
      <circle cx="42" cy="61" r="3" fill="var(--accent)" />
      <circle cx="72" cy="61" r="3" fill="var(--accent)" />
      <ellipse cx="33" cy="80" rx="6" ry="4" fill="var(--accent-fg)" fillOpacity="0.35" />
      <ellipse cx="87" cy="80" rx="6" ry="4" fill="var(--accent-fg)" fillOpacity="0.35" />
      <path d="M54 81 Q60 87 66 81" stroke="var(--accent-fg)" strokeWidth="3" strokeLinecap="round" />
    </svg>
  )
}
