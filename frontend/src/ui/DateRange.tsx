export function DateRange({
  start,
  end,
  onStart,
  onEnd,
  suffix = "",
}: {
  start: string;
  end: string;
  onStart: (value: string) => void;
  onEnd: (value: string) => void;
  suffix?: string;
}) {
  return (
    <>
      <label>
        Début{suffix}
        <input type="date" value={start} onChange={(e) => onStart(e.target.value)} />
      </label>
      <label>
        Fin{suffix}
        <input type="date" value={end} onChange={(e) => onEnd(e.target.value)} />
      </label>
    </>
  );
}
