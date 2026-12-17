import { useEffect, useRef, useState } from "react";
import { AudioLines, Check, Download, Headphones, Loader2, Mic2, Pause, Pencil, Play, Plus, Sparkles, Trash2, Upload, X } from "lucide-react";
import { library, settings, type Catalog, type Delivery, type Profile } from "@/lib/khmerLibrary";
import "./KhmerLibrary.css";

const LAST = "speechlab.khmer.voice";
const empty: Delivery = { name: "", gender: "female", style: "Storytelling", tone: "Natural", emotion: "Natural", speed: 1, pause_ms: 0 };
type Props = {
  dark: boolean;
  text: string;
  onText: (s: string) => void;
  onTake: (s: string) => void;
  onBusy: (v: boolean) => void;
};
type Editor = "import" | "design" | "edit" | "delete";
const displayError = (e: unknown) => e instanceof Error ? e.message : "Please try again.";
const genders = { male: "Male", female: "Female", other: "Other" };
const options = (values: string[]) => values.map(v => <option key={v}>{v}</option>);

export function KhmerLibrary({ dark, text, onText, onTake, onBusy }: Props) {
  const [catalog, setCatalog] = useState<Catalog>();
  const [profile, setProfile] = useState<Profile>();
  const [draft, setDraft] = useState<Delivery>(empty);
  const [filter, setFilter] = useState("");
  const [gender, setGender] = useState("");
  const [mode, setMode] = useState<Editor | null>(null);
  const [form, setForm] = useState<Delivery>(empty);
  const [file, setFile] = useState<File>();
  const [consent, setConsent] = useState(false);
  const [description, setDescription] = useState("");
  const [message, setMessage] = useState("");
  const [task, setTask] = useState("");
  const [playing, setPlaying] = useState("");
  const [take, setTake] = useState<{ url: string; name: string; signature: string }>();
  const sound = useRef<HTMLAudioElement>(null);
  const player = useRef<HTMLAudioElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const busy = !!task;
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!task) return;
    const started = Date.now();
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [task]);
  const taskLabel = task && (elapsed ? task + " · " + elapsed + " s" : task);
  const signature = JSON.stringify([profile?.id, draft, text]);
  const dirty = profile && JSON.stringify(draft) !== JSON.stringify(settings(profile));
  function stop() {
    sound.current?.pause();
    player.current?.pause();
    setPlaying("");
  }
  function choose(p?: Profile) {
    stop();
    setMessage("");
    setProfile(p);
    setDraft(p ? settings(p) : empty);
    if (p) localStorage.setItem(LAST, p.id);
    else localStorage.removeItem(LAST);
  }
  async function load(id = localStorage.getItem(LAST)) {
    const c = await library.list();
    setCatalog(c);
    choose(c.profiles.find(v => v.id === id) ?? c.profiles[0]);
  }
  useEffect(() => { void load().catch(e => setMessage(displayError(e))); }, []);
  useEffect(() => { if (mode) dialog.current?.showModal(); }, [mode]);
  useEffect(() => {
    if (busy || mode || !catalog) return;
    let cancelled = false;
    // Another tab may have imported or removed a voice. Keep unsaved controls intact.
    const refresh = async () => {
      try {
        const next = await library.list();
        if (cancelled) return;
        const saved = next.profiles.find(p => p.id === profile?.id);
        setCatalog(next);
        if (!saved) choose(next.profiles[0]);
        else if (!dirty) {
          setProfile(saved);
          setDraft(settings(saved));
        }
      } catch { /* A temporary server restart should not erase the current draft. */ }
    };
    window.addEventListener("focus", refresh);
    return () => { cancelled = true; window.removeEventListener("focus", refresh); };
  }, [busy, mode, catalog, profile, dirty]);
  useEffect(() => () => { if (take) URL.revokeObjectURL(take.url); }, [take]);
  function open(which: Editor) {
    stop(); setMessage(""); setFile(undefined); setConsent(false); setDescription("");
    setForm(which === "edit" ? draft : empty);
    setMode(which);
  }
  async function run(label: string, op: () => Promise<void>) {
    if (busy) return;
    stop(); setElapsed(0); setTask(label); onBusy(true); setMessage("");
    try { await op(); }
    catch (e) { setMessage(displayError(e)); }
    finally { setTask(""); onBusy(false); }
  }
  async function store() {
    let saved: Profile | undefined;
    if (mode === "delete" && profile) await library.remove(profile.id);
    else if (mode === "design") saved = await library.design(form, description);
    else if (mode === "import" && file) saved = await library.upload(form, file, consent);
    else if (profile) saved = await library.save(profile.id, mode === "edit" ? form : draft);
    setMode(null); setFilter(""); setGender("");
    await load(saved?.id ?? null);
  }
  async function preview(p: Profile, kind: "preview" | "reference" = "preview") {
    const id = p.id + kind;
    const el = sound.current;
    if (!el) return;
    stop();
    if (playing === id) return;
    el.src = library.audio(p, kind);
    setPlaying(id);
    try { await el.play(); }
    catch (e) {
      if ((e as Error).name !== "AbortError") { setPlaying(""); setMessage("Preview unavailable. Refresh the library and try again."); }
    }
  }
  if (!catalog) return <section className="kl" role="status">{message || "Loading Khmer voices…"}
    {message && <button onClick={() => void load().catch(e => setMessage(displayError(e)))}>Retry</button>}</section>;
  const savedComparison = !dirty && text.trim() === catalog.comparison;
  const visible = catalog.profiles.filter(v => (!filter || v.style === filter) && (!gender || v.gender === gender));
  const saveLabel = mode === "delete" ? "Delete profile" : mode === "edit" ? "Save profile" : "Create profile";
  const delivery = (v: Delivery, change: (v: Delivery) => void) => <div className="kl-controls">
    <label>Style<select value={v.style} onChange={e => change({...v, style:e.target.value})}>{options(catalog.styles)}</select></label>
    <label>Emotion<select value={v.emotion} onChange={e => change({...v, emotion:e.target.value})}>{options(catalog.emotions)}</select></label>
    <label>Tone<select value={v.tone} onChange={e => change({...v, tone:e.target.value})}>{options(catalog.tones)}</select></label>
    <label>Speed <span className="kl-value">{v.speed.toFixed(2)}×</span><input type="range" aria-label="Speed" min=".75" max="1.35" step=".05" value={v.speed} onChange={e => change({...v, speed:Number(e.target.value)})}/></label>
    <label>Extra pause <span className="kl-value">{v.pause_ms} ms</span><input type="range" aria-label="Extra pause" min="0" max="1500" step="50" value={v.pause_ms} onChange={e => change({...v,pause_ms:Number(e.target.value)})}/></label>
  </div>;
  return <section className={"kl " + (dark ? "kl-dark" : "")} aria-label="Khmer voice library">
    <audio ref={sound} onEnded={() => setPlaying("")} />
    <header className="kl-row">
      <div><h2>Khmer Voice Library</h2><span className="kl-muted">{catalog.profiles.length} local profiles · VoxCPM2</span></div>
      <div className="kl-group">
        <button disabled={busy} onClick={() => open("import")}><Upload/> Import</button>
        <button className="kl-primary" disabled={busy} onClick={() => open("design")}><Plus/> Design voice</button>
      </div>
    </header>
    {!mode && message && <p role="alert">{message}</p>}
    <div className="kl-row kl-filter">
      <span className="kl-group"><Headphones/> Compare voices</span>
      <div className="kl-group">
        <select aria-label="Filter gender" value={gender} onChange={e => setGender(e.target.value)}>
          <option value="">All genders</option>{Object.entries(genders).map(([k,v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select aria-label="Filter style" value={filter} onChange={e => setFilter(e.target.value)}><option value="">All styles</option>{options(catalog.styles)}</select>
      </div>
    </div>
    <p className="kl-comparison" lang="km">{catalog.comparison}</p>
    <div className="kl-grid">
      {visible.map(p => {
        const active = p.id === profile?.id;
        const audible = playing === p.id + "preview";
        return <div key={p.id} className={"kl-card" + (active ? " selected" : "")}>
          <button className="kl-select" aria-pressed={active} aria-label={"Select " + p.name} disabled={busy} onClick={() => choose(p)}>
            <span><strong>{p.name}</strong>{active && <Check/>}</span>
            <small>{genders[p.gender]} · {p.style}</small>
          </button>
          <button className="kl-preview" aria-label={(audible ? "Stop " : "Preview ") + p.name} title={audible ? "Stop preview" : "Play comparison"} onClick={() => void preview(p)}>
            {audible ? <Pause/> : <Play/>}
          </button>
        </div>;
      })}
    </div>
    {!visible.length && <p className="kl-muted">{catalog.profiles.length ? "No matches. Try another filter." : "Import a recording or design your first voice."}</p>}
    {profile && <fieldset disabled={busy} className="kl-studio">
      <div className="kl-row">
        <span className="kl-group"><Mic2/><strong>{profile.name}</strong><small>{profile.origin}</small></span>
        <div className="kl-group">
          <button onClick={() => void preview(profile, "reference")}>{playing === profile.id + "reference" ? <Pause/> : <AudioLines/>} Reference</button>
          <button aria-label="Edit profile" title="Edit profile" onClick={() => open("edit")}><Pencil/></button>
          <button aria-label="Delete profile" title="Delete profile" onClick={() => open("delete")}><Trash2/></button>
        </div>
      </div>
      {delivery(draft, setDraft)}
      <div className="kl-row kl-help">
        <small>Emotion and tone guide delivery. Pauses add time between sentences.</small>
        {dirty && <div className="kl-group"><button onClick={() => setDraft(settings(profile))}>Reset</button>
          <button onClick={() => void run("Saving preview", store)}><Check/> Save defaults</button></div>}
      </div>
      <div className="kl-row"><label htmlFor="kl-script">Khmer script</label>
        <button className="kl-link" onClick={() => onText(catalog.comparison)}>Use comparison text</button></div>
      <textarea id="kl-script" lang="km" value={text} onChange={e => onText(e.target.value)} placeholder="សរសេរ ឬបិទភ្ជាប់អត្ថបទនៅទីនេះ…" maxLength={5000}/>
      <div className="kl-row">
        <small>{text.length.toLocaleString()} / 5,000</small>
        <button className="kl-primary" disabled={!text.trim()} onClick={() => void run(savedComparison ? "Loading comparison" : "Generating", async () => {
          const blob = savedComparison
            ? await library.comparison(profile)
            : await library.render(profile.id, text, draft);
          setTake({url: URL.createObjectURL(blob), name: profile.name, signature});
          onTake(text);
        })}>{busy ? <Loader2 className="animate-spin"/> : <Sparkles/>}{taskLabel || (savedComparison ? "Load saved narration" : "Generate narration")}</button>
      </div>
      {busy && elapsed >= 45 && <small role="status">New speech can take several minutes when memory is low. You can still play the saved previews above.</small>}
      {take && <div className="kl-result">
        <span>{signature === take.signature ? "Current take" : "Previous take"} · {take.name}</span>
        <audio ref={player} controls src={take.url} onPlay={() => { sound.current?.pause(); setPlaying(""); }} />
        <a href={take.url} download={take.name + "-khmer.wav"}><Download/> WAV</a>
      </div>}
    </fieldset>}
    {mode && <dialog ref={dialog} aria-label={saveLabel} onCancel={e => { if (busy) e.preventDefault(); else {setMessage(""); setMode(null);} }}>
      <form onSubmit={e => {e.preventDefault(); void run(mode === "delete" ? "Deleting" : "Preparing preview",store);}}>
        <div className="kl-row"><h2>{mode === "design" ? "Design an original voice" : mode === "import" ? "Import a recording" : mode === "edit" ? "Edit profile" : "Delete this profile?"}</h2>
          <button type="button" aria-label="Close" disabled={busy} onClick={() => {setMessage(""); setMode(null);}}><X/></button></div>
        {mode === "delete" ? <p>Remove {profile?.name}, the saved reference and the comparison clip from this Mac? This cannot be undone.</p> :
        <fieldset disabled={busy}>
          <div className="kl-name"><label>Name<input required maxLength={48} value={form.name} onChange={e => setForm({...form,name:e.target.value})} placeholder="Profile name"/></label>
            <label>Gender<select value={form.gender} onChange={e => setForm({...form,gender:e.target.value as Delivery["gender"]})}>
              {Object.entries(genders).map(([k,v]) => <option key={k} value={k}>{v}</option>)}</select></label></div>
          {mode === "design" && <label>Voice description<textarea required value={description} maxLength={320} onChange={e => setDescription(e.target.value)} placeholder="A clear, low voice with a gentle rhythm and a hint of amusement."/></label>}
          {mode === "import" && <>
            <label>Reference audio<input required type="file" accept=".wav,.flac,.ogg,.mp3,.m4a" onChange={e => setFile(e.target.files?.[0])}/></label>
            <small>Choose one speaker, ideally 5–12 seconds. WAV, FLAC, OGG, MP3 or M4A, up to 60 seconds and 24 MB. We reduce noise, trim silence, level volume and keep up to 15 seconds locally.</small>
            <label className="kl-consent"><input type="checkbox" required checked={consent} onChange={e => setConsent(e.target.checked)}/> This is my voice or I have permission to clone it.</label>
          </>}
          {delivery(form, setForm)}
          <p className="kl-muted">Saved voices use a fixed reference. The comparison preview is generated on this Mac.</p>
        </fieldset>}
        {message && <p role="alert">{message}</p>}
        <div className="kl-actions">
          <button type="button" disabled={busy} onClick={() => {setMode(null);setMessage("");}}>Cancel</button>
          <button className={mode === "delete" ? "kl-danger" : "kl-primary"} disabled={busy || (mode !== "delete" && (!form.name.trim() || (mode === "design" && !description.trim()) || (mode === "import" && (!file || !consent))))}>
            {busy && <Loader2 className="animate-spin"/>}{taskLabel || saveLabel}
          </button>
        </div>
      </form>
    </dialog>}
  </section>;
}
