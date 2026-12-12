import folds from "./rolling.json";
import { useRef, useState } from "react";
import data from "./forecast.json";

const models = { forest: "Random forest", last: "Previous interval", weekly: "Previous week" };
const errors = data.actual.map((value, i) => Math.abs(value - data.forest[i]));
const worst = errors.indexOf(Math.max(...errors));
const time = i => String(Math.floor((i % 48) / 2)).padStart(2, "0") + (i % 2 ? ":30" : ":00");
const control = "rounded-md border border-slate-300 px-3 py-2 text-xs font-bold hover:bg-slate-100";

export default function ForecastReplay() {
  const dialog = useRef(null);
  const [index, setIndex] = useState(20);
  const [baseline, setBaseline] = useState("last");
  const day = Math.floor(index / 48);
  const slots = Array.from({ length: 48 }, (_, i) => day * 48 + i);
  const max = Math.ceil(Math.max(...slots.map(i =>
    Math.max(data.actual[i], data.forest[i] + data.radius, data[baseline][i])
  )) / 10) * 10;
  const x = i => 40 + (i % 48) * 16;
  const y = n => 210 - 190 * Math.max(0, n) / max;
  const line = (key, offset = 0, order = slots) =>
    order.map(i => [x(i), y(data[key][i] + offset)].join(",")).join(" ");
  const forecast = data.forest[index];

  return <>
    <button className="rounded-md bg-blue-50 px-3 py-2 text-xs font-bold text-blue-700 hover:bg-blue-100"
      onClick={() => dialog.current.showModal()}>Forecast lab</button>
    <dialog ref={dialog} aria-labelledby="lab-title"
      className="m-auto max-h-[94vh] w-[960px] max-w-[96vw] rounded-2xl bg-white p-5 text-slate-900 shadow-xl backdrop:bg-slate-950/60 sm:p-7">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-blue-700">UCI CalIt2 · Historical replay</p>
          <h2 id="lab-title" className="mt-1 text-2xl font-black">Entrance traffic · 30 minutes ahead</h2>
          <p className="mt-1 text-sm text-slate-600">One building entrance in 2005. Independent of the stadium simulation.</p>
        </div>
        <button className={control} onClick={() => dialog.current.close()}>Close</button>
      </div>
      <div className="my-5 flex flex-wrap gap-2">
        <select className={control} aria-label="Replay date" value={day}
          onChange={e => setIndex(Number(e.target.value) * 48 + index % 48)}>
          {data.dates.map((date, i) => <option key={date} value={i}>{date}</option>)}
        </select>
        <select className={control} aria-label="Comparison series" value={baseline}
          onChange={e => setBaseline(e.target.value)}>
          <option value="last">Previous interval</option>
          <option value="weekly">Previous week</option>
        </select>
        <button className={control} onClick={() => setIndex(worst)}>Jump to largest miss</button>
      </div>
      <div className="rounded-xl bg-slate-950 p-4 text-white">
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm font-bold tabular-nums">
          <span>Ending {time(index)}</span>
          <span className="text-teal-300">Actual {data.actual[index]}</span>
          <span className="text-blue-300">Forest {forecast.toFixed(1)}</span>
          <span className="text-amber-300">{models[baseline]} {data[baseline][index]}</span>
          <span>Absolute error {errors[index].toFixed(1)}</span>
        </div>
        <svg viewBox="0 0 820 242" className="w-full" role="img" aria-label="Entries per half hour, forecasts and comparison">
          {[0, max / 2, max].map(n => <g key={n}>
            <path d={`M40 ${y(n)}h752`} stroke="#334155" />
            <text x="4" y={y(n) + 4} fill="#cbd5e1" fontSize="13">{n}</text>
          </g>)}
          {slots.filter(i => i % 8 === 0).map(i =>
            <text key={i} x={x(i)} y="232" fill="#cbd5e1" fontSize="13">{time(i)}</text>)}
          <polygon fill="#3b82f6" opacity=".22"
            points={line("forest", data.radius) + " " + line("forest", -data.radius, [...slots].reverse())} />
          <polyline fill="none" stroke="#fcd34d" strokeDasharray="5 4" strokeWidth="1.5" points={line(baseline)} />
          <polyline fill="none" stroke="#93c5fd" strokeWidth="3" points={line("forest")} />
          <polyline fill="none" stroke="#5eead4" strokeWidth="2" points={line("actual")} />
          <path stroke="white" strokeDasharray="3 4" d={`M${x(index)} 14v196`} />
          <circle cx={x(index)} cy={y(data.actual[index])} r="4" fill="#5eead4" />
          {slots.map(i => <rect key={i} x={x(i)-8} width="16" height="215" fill="transparent"
            onPointerEnter={() => setIndex(i)} onClick={() => setIndex(i)} />)}
        </svg>
        <input aria-label="Half-hour interval" aria-valuetext={time(index)} type="range"
          className="w-full accent-blue-400" min="0" max="47" value={index % 48}
          onChange={e => setIndex(day * 48 + Number(e.target.value))} />
        <p className="text-xs text-slate-300">Blue band · 90% target · observed coverage {(100 * data.coverage).toFixed(1)}% overall and {(100 * data.peakCoverage).toFixed(1)}% at peaks</p>
      </div>
      <h3 className="mt-5 font-bold">Mean absolute error · entries per half hour</h3>
      <table className="my-2 w-full text-right text-sm tabular-nums">
        <thead className="text-slate-500"><tr><th className="text-left">Method</th><th>All ({data.actual.length})</th><th>Peak ({data.peakCount})</th></tr></thead>
        <tbody>{Object.entries(models).map(([key, label]) =>
          <tr key={key} className="border-t border-slate-200"><td className="py-1 text-left">{label}</td>
            <td>{data.metrics[key].mae.toFixed(3)}</td><td>{data.metrics[key].peakMae.toFixed(3)}</td></tr>)}</tbody>
      </table>
      <p className="text-xs leading-5 text-slate-600">Lower is better. Peaks are intervals with at least {data.peak} observed entries.
        The forest improves average error but misses abrupt surges. The previous interval performs better at peaks.
        {" "}<a href="https://doi.org/10.24432/C5NG78" className="underline">Hutchins, UCI · CC BY 4.0</a></p>
      <details className="mt-4 border-t pt-3">
        <summary className="cursor-pointer text-sm font-bold">Rolling validation · 7 weekly refits</summary>
        <p className="my-2 text-xs text-slate-600">Overlapping historical analysis, independent of the fixed replay above.
          Each model reserves two weeks for calibration. Median uses all previous weeks at the same slot.</p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[500px] text-right text-xs tabular-nums">
            <thead><tr>{["Week", "Forest MAE", "Last MAE", "Median MAE", "Band width", "Coverage", "Peak coverage"]
              .map(name => <th className="p-1" key={name}>{name}</th>)}</tr></thead>
            <tbody>{folds.map(f => <tr key={f.week} className="border-t">
              {[f.week, f.mae.forest, f.mae.last, f.mae.median, f.width,
                (100*f.coverage).toFixed(1)+"%", f.peakCoverage == null ? "—" : (100*f.peakCoverage).toFixed(1)+"%"]
                .map((value,i) => <td className="p-1" key={i}>{value}</td>)}
            </tr>)}</tbody>
          </table>
        </div>
      </details>
    </dialog>
  </>;
}
