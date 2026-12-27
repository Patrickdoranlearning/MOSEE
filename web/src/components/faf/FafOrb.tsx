import './faf.css'

export type OrbState = 'idle' | 'thinking' | 'speaking' | 'error'

/** FAF's face: Herbie's orb. It moves faster while FAF is working. */
export function FafOrb({ state = 'idle', size, className = '' }: { state?: OrbState; size: number; className?: string }) {
  return (
    <span
      aria-hidden="true"
      data-state={state}
      className={`faf-orb ${className}`}
      style={{ width: size, height: size, ['--faf-orb-size' as string]: `${size}px` }}
    >
      <span className="faf-orb__aura" />
      <span className="faf-orb__body" />
      <span className="faf-orb__gloss" />
    </span>
  )
}
