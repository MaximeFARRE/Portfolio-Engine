export default function DateRange({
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
        <input type="date" value={start} onChange={(event) => onStart(event.target.value)} />
      </label>
      <label>
        Fin{suffix}
        <input type="date" value={end} onChange={(event) => onEnd(event.target.value)} />
      </label>
    </>
  );
}
