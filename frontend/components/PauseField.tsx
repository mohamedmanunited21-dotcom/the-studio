// Slider and number box share one value, so what is shown is exactly what is sent.
export default function PauseField(props: { id: string; label: string; value: number; min: number; max: number; step: number; onChange: (value: number) => void }) {
  const { id, label, value, min, max, step, onChange } = props;
  const clamp = (n: number) => Math.min(max, Math.max(min, n));
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="slider-number">
        <input id={id} type="range" min={min} max={max} step={step} value={value} onChange={e => onChange(Number(e.target.value))} />
        <span className="num-wrap">
          <input
            type="number"
            inputMode="numeric"
            aria-label={`${label} بالمللي ثانية`}
            min={min}
            max={max}
            step={1}
            value={value}
            onChange={e => {
              const n = Number(e.target.value);
              if (Number.isFinite(n)) onChange(clamp(Math.round(n)));
            }}
          />
          <em>ms</em>
        </span>
      </div>
    </div>
  );
}

