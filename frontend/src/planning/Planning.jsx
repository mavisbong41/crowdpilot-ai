import { useEffect, useState } from "react";
import { IconRadar } from "../components/icons.jsx";

const endpoint = (import.meta.env.VITE_API_BASE_URL || "") + "/api/planning";
const money = cents => new Intl.NumberFormat("en-SG", {
  currency: "SGD", style: "currency", maximumFractionDigits: 2,
}).format(cents / 100);
const button = "rounded-lg px-4 py-2.5 text-sm font-bold bg-blue-700 text-white hover:bg-blue-800 disabled:opacity-40";
const secondary = "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold hover:bg-slate-100";
const card = "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm";
const initial = { budget_minor: 65000, objective: "min_cost", demand: {desk_a: 3, desk_b: 2, available: 6, hours: 4} };
const roles = {planner: "Mei · Planner", reviewer: "Alex · Reviewer", executor: "Sam · Executor", other: "Lee · Other company"};
const messages = {
  no_evidence: "No authorized playbook entry. Ask the supervisor for guidance.",
  cost: "Both options meet demand. Choose the lower quote.",
  coverage: "Both options fit. Include the extra relief position.",
  only_feasible: "Only the base shift meets the constraints.",
  budget_gap: "No affordable allocation. Return the budget for review.",
  staff_gap: "Insufficient staffing. Pricing skipped.",
};

async function api(token, path, data, signal) {
  const response = await fetch(endpoint + path, {
    method: data ? "POST" : "GET", signal, cache: "no-store",
    headers: {Authorization: "Bearer " + token, "Content-Type": "application/json"},
    body: data ? JSON.stringify(data) : undefined,
  });
  const value = await response.json();
  if (!response.ok) throw new Error(typeof value.detail === "string" ? value.detail : "Check the inputs.");
  return value;
}

function Scenario({body, change}) {
  return <section className={card}>
    <h2 className="mb-4 font-bold">Shift requirements</h2>
    <div className="grid grid-cols-2 gap-3">
      {Object.entries({desk_a:"Desk A", desk_b:"Desk B", available:"Staff available", hours:"Hours"}).map(([key, name]) =>
        <label key={key} className="text-xs font-semibold text-slate-600">{name}
          <input className="mt-1 w-full rounded-lg border p-2 text-base text-slate-900" type="number"
            min={key === "available" ? 0 : 1} max={key === "hours" ? 12 : key === "available" ? 100 : 50}
            value={body.demand[key]} onChange={e => change({...body, demand: {...body.demand, [key]: Number(e.target.value)}})} />
        </label>)}
    </div>
    <div className="mt-6 flex items-center justify-between">
      <label htmlFor="budget" className="text-sm font-bold">Budget · SGD</label>
      <input type="number" className="w-28 rounded-lg border p-2 text-right font-bold" id="budget"
        min="0" step="1" value={body.budget_minor / 100}
        onChange={e => change({...body, budget_minor: Math.round(Number(e.target.value) * 100)})} />
    </div>
    <input type="range" aria-label="Budget slider" min="0" max={Math.max(1000, body.budget_minor / 100)}
      className="my-3 w-full accent-blue-700" value={body.budget_minor / 100}
      onChange={e => change({...body, budget_minor: Number(e.target.value) * 100})} />
    <div className="grid grid-cols-3 gap-2">{[500,580,650].map(n =>
      <button key={n} className={secondary} onClick={() => change({...body, budget_minor:n * 100})}>S${n}</button>)}</div>
    <label className="mt-5 block text-sm font-bold">Objective
      <select className="mt-2 w-full rounded-lg border bg-white p-2 font-normal" value={body.objective}
        onChange={e => change({...body, objective:e.target.value})}>
        <option value="min_cost">Minimize spend</option><option value="reserve">Prefer a relief position</option>
      </select>
    </label>
    <p className="mt-4 text-xs leading-5 text-slate-500">Sample contract · S$25 per person per hour + S$40 fixed. The quote includes up to one relief position.</p>
  </section>;
}

function Comparison({quote}) {
  if (!quote) return null;
  return <>
    <div className="grid gap-3 sm:grid-cols-2">
      {quote.options.map(option => <div key={option.id} className={option.id === quote.selected ?
        "rounded-2xl bg-slate-950 p-5 text-white" : card}>
        <div className="flex justify-between gap-2 text-sm font-bold">
          {option.reserve ? "With relief" : "Base shift"}
          <span className={option.id === quote.selected ? "text-teal-300" : "text-slate-500"}>
            {option.id === quote.selected ? "Selected" : option.feasible ? "Feasible" : "Over budget"}
          </span>
        </div>
        <p className="my-3 text-3xl font-black tabular-nums">{money(option.cost_minor)}</p>
        <p className="text-sm">{option.headcount} staff · {money(Math.abs(option.balance_minor))} {option.feasible ? "left" : "over"}</p>
      </div>)}
    </div>
    {!quote.selected && <div role="status" className="rounded-xl bg-amber-100 p-4 text-sm font-semibold text-amber-950">
      {messages[quote.reason]} {quote.staff_gap ? "Short by " + quote.staff_gap + " staff." : "Short by " + money(quote.budget_gap_minor) + "."}
    </div>}
    <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
      {quote.trace.join(" → ").replaceAll("_"," ")} · {quote.rate_version}
    </p>
  </>;
}

function Workspace({token, id, select}) {
  const [actor, setActor] = useState(null);
  const [recent, setRecent] = useState([]);
  const [plan, setPlan] = useState(null);
  const [body, setBody] = useState(initial);
  const [quote, setQuote] = useState(null);
  const [brief, setBrief] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const isPlanner = actor?.role === "planner";
  const version = plan && {revision:plan.revision, digest:plan.digest};

  useEffect(() => {
    const controller = new AbortController();
    const get = path => api(token, path, null, controller.signal);
    (async () => {
      const identity = await get("/session");
      const list = await get("/plans");
      setRecent(list);
      setActor(identity);
      if (id) {
        const current = await get("/plans/" + id);
        setPlan(current);
        if (current.proposal) setBody(current.proposal);
      }
    })().catch(e => {if (!controller.signal.aborted) setError(e.message);});
    return () => controller.abort();
  }, [token, id]);

  useEffect(() => {
    if (!isPlanner || (id && !plan)) return;
    const controller = new AbortController();
    const timer = setTimeout(() => api(token, "/options", body, controller.signal)
      .then(setQuote).catch(e => {if (!controller.signal.aborted) setError(e.message);}), 120);
    return () => {clearTimeout(timer); controller.abort();};
  }, [token, body, isPlanner, id, plan]);

  async function submit(path, data) {
    setBusy(true);
    setError("");
    try {
      const value = await api(token, path, data);
      if (path === "/brief") setBrief(value);
      else if (path === "/plans") select(value.id);
      else {
        setPlan(value);
        setRecent(items => items.map(item => item.id === value.id ? value : item));
        setDirty(false);
      }
    } catch (e) {setError(e.message);}
    finally {setBusy(false);}
  }

  const path = "/plans/" + id;
  return <>
    {error && <p role="alert" className="mb-4 rounded-xl bg-rose-100 p-4 text-sm font-medium text-rose-900">{error}</p>}
    {actor && <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
      <p className="text-sm font-semibold">{actor.tenant} / {actor.venue} · {actor.subject} · {actor.role}</p>
      <select className={secondary} aria-label="Recent plans" value={id}
        onChange={e => select(e.target.value)} disabled={busy}>
        <option value="">{isPlanner ? "New plan" : "Select a plan"}</option>
        {recent.map(row => <option key={row.id} value={row.id}>{row.id.slice(0,8)} · v{row.revision} · {row.state}</option>)}
      </select>
    </div>}
    {actor && (!id || plan) && <div className="grid items-start gap-5 lg:grid-cols-[340px_1fr]">
      {isPlanner ? <fieldset disabled={busy || !!plan?.receipt}>
        <Scenario body={body} change={value => {setDirty(true); setBody(value); setQuote(null); setBrief(null); setError("");}} />
      </fieldset> : <section className={card}>
        <h2 className="font-bold">Review desk</h2>
        {plan ? <div className="mt-3 space-y-2 text-sm">
          <p>Selected option · {plan.selected || plan.quote?.selected}</p>
          {plan.proposal && <>
            <p>Budget · {money(plan.proposal.budget_minor)}</p>
            <p>Desk A · {plan.proposal.demand.desk_a} / Desk B · {plan.proposal.demand.desk_b}</p>
            <p>{plan.proposal.demand.hours} hours · {plan.proposal.demand.available} available</p>
            <p>Goal · {plan.proposal.objective.replaceAll("_"," ")}</p>
          </>}
        </div> : <p className="mt-3 text-sm">Select a submitted plan to continue.</p>}
      </section>}
      <div className="min-w-0 space-y-4">
        <Comparison quote={isPlanner ? quote : plan?.quote} />
        {isPlanner && quote && !plan?.receipt && <div className="flex flex-wrap gap-2">
          <button className={secondary} disabled={busy} onClick={() => submit("/brief", body)}>Explain choice</button>
          <button className={button} disabled={!quote.selected || busy}
            onClick={() => plan ? submit(path + "/revise", {...version, proposal:body}) : submit("/plans", body)}>
            {plan ? "Submit new revision" : "Submit for review"}</button>
        </div>}
        {brief && <p className="rounded-xl bg-blue-50 p-4 text-sm">{messages[brief.summary]} · {brief.source}</p>}
        {brief?.evidence && <figure className={card}>
          <figcaption className="text-xs font-bold text-blue-700">{brief.evidence.ref}</figcaption>
          <blockquote className="mt-2 text-sm">{brief.evidence.text}</blockquote>
        </figure>}
        {plan && <section className={card}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-bold">Decision log · v{plan.revision}</h2>
            <span className="rounded-full bg-blue-50 px-3 py-1 text-sm font-bold text-blue-800">{plan.state}</span>
          </div>
          {dirty && <p className="mt-3 text-sm text-amber-800">Unsaved changes. This log applies to the saved version.</p>}
          <ol className="my-4 divide-y text-sm">{plan.events.map(e =>
            <li key={e.seq} className="flex flex-wrap justify-between gap-2 py-2">
              <span>v{e.revision} · {e.actor} · <strong>{e.event}</strong></span>
              <time className="text-xs text-slate-500">{e.created} UTC</time>
            </li>)}</ol>
          {actor.role === "reviewer" && plan.state === "pending" && <div className="flex gap-2">
            {["approved","rejected"].map(decision => <button key={decision}
              className={decision === "approved" ? button : secondary} disabled={busy}
              onClick={() => submit(path + "/decision", {...version,decision})}>{decision === "approved" ? "Approve" : "Reject"}</button>)}
          </div>}
          {actor.role === "executor" && plan.state === "approved" && <button className={button} disabled={busy}
            onClick={() => submit(path + "/simulate", version)}>Simulate once</button>}
          {plan.receipt && <p className="break-all text-sm text-teal-800">Simulation receipt · {plan.receipt}</p>}
        </section>}
      </div>
    </div>}
  </>;
}

export default function Planning() {
  const [token, setToken] = useState("");
  const [id, select] = useState("");
  const [demo, setDemo] = useState(null);
  useEffect(() => {
    fetch(endpoint + "/mode").then(r => r.json()).then(x => setDemo(x.demo)).catch(() => setDemo("offline"));
  }, []);
  return <main className="mx-auto min-h-screen max-w-6xl px-4 py-6 sm:px-8">
    <header className="mb-8 flex flex-wrap items-center justify-between gap-3">
      <a href="#home" className="flex items-center gap-2 font-black text-blue-700"><IconRadar className="h-6 w-6"/> CrowdPilot</a>
      {demo === true ? <select aria-label="Demo identity" className={secondary} value={token} onChange={e => setToken(e.target.value)}>
        <option value="">Choose a demo identity</option>
        {Object.entries(roles).map(([role,name]) => <option key={role} value={"demo-" + role}>{name}</option>)}
      </select> : token && <button className={secondary} onClick={() => {setToken(""); select("");}}>Sign out</button>}
    </header>
    <p className="text-xs font-bold uppercase tracking-widest text-blue-700">{demo === true ? "Demo identities · " : ""}Simulation only</p>
    <h1 className="mt-2 text-3xl font-black tracking-tight">Staffing & budget</h1>
    <p className="mb-6 mt-2 text-sm text-slate-600">Compare two desk allocations, review a quote and simulate an approved shift.</p>
    {demo === "offline" && <p role="alert">Planning service unavailable. Start the workspace API or local demo.</p>}
    {demo === false && !token && <form className={card} onSubmit={e => {e.preventDefault(); setToken(e.target.elements.secret.value);}}>
      <input className="mr-3 rounded-lg border p-2" type="password" required name="secret" placeholder="Workspace token" aria-label="Workspace token"/>
      <button className={button}>Sign in</button></form>}
    {demo === true && !token && <section className={card}>
      <h2 className="font-bold">Try the approval workflow</h2>
      <p className="my-3 text-sm">Create a plan as Mei. Switch to Alex for review, then Sam for a simulated receipt. Lee belongs to a separate company.</p>
      <button className={button} onClick={() => setToken("demo-planner")}>Start as planner</button>
    </section>}
    {token && <Workspace key={(demo === true ? token : "private") + id} token={token} id={id} select={select}/>}
  </main>;
}
