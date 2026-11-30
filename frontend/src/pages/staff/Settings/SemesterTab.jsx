import { useEffect, useState } from "react";
import { FiCalendar, FiDownload, FiLock, FiPlus, FiTrash2 } from "react-icons/fi";
import ExcelJS from "exceljs";
import { Section } from "../../../components/common/ui.jsx";
import { useConfirm } from "../../../components/common/ConfirmDialog.jsx";
import { api } from "../../../api/client.js";
import { formatEventDate } from "../../../utils/events.js";

const TERMS = [
  { value: "1ST", label: "1st Semester" },
  { value: "2ND", label: "2nd Semester" },
  { value: "SUMMER", label: "Summer" },
];

// The clearance list of a semester as Excel: the saved final list once it is closed.
async function downloadClearance(semester) {
  const { rows, final } = await api.semesters.clearance(semester.semester_id);
  const wb = new ExcelJS.Workbook();
  const ws = wb.addWorksheet("Clearance");
  ws.addRow([`Clearance list — ${semester.label}${final ? "" : " (as of today; the semester is not closed)"}`]).font = { bold: true, size: 13 };
  ws.addRow([`${rows.filter((r) => r.cleared).length} of ${rows.length} students cleared`]);
  ws.addRow([]);
  const header = ws.addRow(["Student Number", "Name", "Program", "Year", "Section", "Requirement points", "Event points", "Total", "Target", "Cleared"]);
  header.font = { bold: true, color: { argb: "FF2A0507" } };
  header.eachCell((c) => { c.fill = { type: "pattern", pattern: "solid", fgColor: { argb: "FFF2B400" } }; });
  rows.forEach((r) => ws.addRow([r.student_id, r.name, r.program, r.year_level, r.section, r.requirement_points, r.event_points, r.total, r.target, r.cleared ? "Yes" : "No"]));
  [16, 32, 28, 6, 12, 18, 12, 8, 8, 9].forEach((w, i) => { ws.getColumn(i + 1).width = w; });
  ws.getColumn(1).numFmt = "@";
  ws.views = [{ state: "frozen", ySplit: 4 }];
  const blob = new Blob([await wb.xlsx.writeBuffer()], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `oasis-clearance-${semester.school_year}-${semester.term.toLowerCase()}.xlsx`;
  a.click();
  URL.revokeObjectURL(url);
}

function nextSuggestion(active) {
  if (!active) {
    const y = new Date().getFullYear();
    return { school_year: `${y}-${y + 1}`, term: "1ST" };
  }
  const [a] = active.school_year.split("-").map(Number);
  if (active.term === "1ST") return { school_year: active.school_year, term: "2ND" };
  if (active.term === "2ND") return { school_year: active.school_year, term: "SUMMER" };
  return { school_year: `${a + 1}-${a + 2}`, term: "1ST" };
}

function AddSemesterForm({ active, onAdded }) {
  const suggestion = nextSuggestion(active);
  const [form, setForm] = useState({ ...suggestion, start_date: "", end_date: "" });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    if (!form.start_date || !form.end_date) return setError("Enter the start and end dates.");
    setSaving(true);
    try {
      await api.semesters.create(form);
      setError("");
      setForm({ ...nextSuggestion({ ...form }), start_date: "", end_date: "" });
      onAdded();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[1fr_1fr_1fr_1fr_auto] sm:items-end">
      <label className="block"><span className="label mb-1.5 block">School year</span>
        <input className="input" value={form.school_year} onChange={set("school_year")} placeholder="2027-2028" /></label>
      <label className="block"><span className="label mb-1.5 block">Term</span>
        <select className="input" value={form.term} onChange={set("term")}>
          {TERMS.map((t) => <option key={t.value} value={t.value} className="text-black">{t.label}</option>)}
        </select></label>
      <label className="block"><span className="label mb-1.5 block">Start</span>
        <input type="date" className="input" value={form.start_date} onChange={set("start_date")} /></label>
      <label className="block"><span className="label mb-1.5 block">End</span>
        <input type="date" className="input" value={form.end_date} onChange={set("end_date")} /></label>
      <button type="submit" disabled={saving} className="btn-primary"><FiPlus size={14} /> Add</button>
      {error && <p className="text-sm text-neon-pink sm:col-span-5">{error}</p>}
    </form>
  );
}

export default function SemesterTab() {
  const confirm = useConfirm();
  const [semesters, setSemesters] = useState(null);
  const [nextId, setNextId] = useState("");
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = () => api.semesters.list().then(setSemesters).catch((e) => setNotice({ type: "error", text: e.message }));
  useEffect(() => { load(); }, []);

  if (!semesters) return <Section><p className="text-sm muted">Loading semesters...</p></Section>;
  const active = semesters.find((s) => s.is_active);
  const planned = semesters.filter((s) => !s.is_active && !s.closed_at);
  const past = semesters.filter((s) => s.closed_at);
  const chosenNext = planned.find((s) => s.semester_id === nextId) || planned[planned.length - 1];

  const close = async () => {
    if (!active || !chosenNext) return;
    const ok = await confirm({
      title: "Close semester",
      message: `Close ${active.label}? Each student's points, target and clearance are saved as the final list, the semester becomes read-only, and ${chosenNext.label} starts with zero points. This cannot be undone.`,
      confirmLabel: "Close semester",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await api.semesters.close(active.semester_id, chosenNext.semester_id);
      setNotice({ type: "success", text: `${active.label} is closed. ${chosenNext.label} is now active.` });
      load();
    } catch (e) {
      setNotice({ type: "error", text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const remove = async (s) => {
    if (!(await confirm({ title: "Remove semester", message: `Remove the planned ${s.label}?`, confirmLabel: "Remove", danger: true }))) return;
    try { await api.semesters.remove(s.semester_id); load(); } catch (e) { setNotice({ type: "error", text: e.message }); }
  };

  const download = async (s) => {
    try { await downloadClearance(s); } catch (e) { setNotice({ type: "error", text: e.message || "Could not create the file." }); }
  };

  return (
    <div className="flex flex-col gap-5">
      {notice && (
        <div className={`rounded-lg border px-4 py-3 text-sm ${notice.type === "success" ? "border-green-400/30 bg-green-500/10 text-green-200" : "border-red-400/30 bg-red-500/10 text-red-200"}`}>
          {notice.text}
        </div>
      )}

      <Section title="Active semester">
        {active ? (
          <div className="flex flex-col gap-4">
            <div>
              <p className="flex items-center gap-2 text-lg font-bold"><FiCalendar className="text-gold" /> {active.label}</p>
              <p className="mt-1 text-sm muted">
                {formatEventDate(active.start_date)} – {formatEventDate(active.end_date)} · {active.events} event{active.events === 1 ? "" : "s"} ({active.open_events} not closed) · {active.requirements} requirement{active.requirements === 1 ? "" : "s"}
              </p>
              <p className="mt-2 text-xs muted">New events and requirements belong to this semester, and clearance is computed from it.</p>
            </div>
            <div className="flex flex-wrap items-end gap-3">
              <button type="button" onClick={() => download(active)} className="btn-ghost"><FiDownload size={14} /> Clearance list so far</button>
              {planned.length > 0 && (
                <label className="block"><span className="label mb-1.5 block">Next semester</span>
                  <select className="input" value={chosenNext?.semester_id || ""} onChange={(e) => setNextId(e.target.value)}>
                    {planned.map((s) => <option key={s.semester_id} value={s.semester_id} className="text-black">{s.label}</option>)}
                  </select></label>
              )}
              <button type="button" onClick={close} disabled={busy || !chosenNext || active.open_events > 0} className="btn-danger">
                <FiLock size={14} /> {busy ? "Closing..." : "Close semester"}
              </button>
            </div>
            {active.open_events > 0 && <p className="text-xs text-yellow-200">Close every event of this semester first ({active.open_events} still open or upcoming).</p>}
            {!chosenNext && <p className="text-xs text-yellow-200">Add the next semester below before closing this one.</p>}
          </div>
        ) : (
          <p className="text-sm muted">No semester is active yet. Add one below; the first one starts right away.</p>
        )}
      </Section>

      <Section title="Add a semester">
        <AddSemesterForm active={planned[planned.length - 1] || active} onAdded={load} />
        {planned.length > 0 && (
          <ul className="mt-4 space-y-2">
            {planned.map((s) => (
              <li key={s.semester_id} className="surface-inset flex items-center justify-between gap-3 px-3 py-2 text-sm">
                <span><b>{s.label}</b> <span className="muted">· {formatEventDate(s.start_date)} – {formatEventDate(s.end_date)} · planned</span></span>
                <button type="button" onClick={() => remove(s)} className="btn-icon" aria-label={`Remove ${s.label}`}><FiTrash2 size={14} /></button>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Past semesters">
        {past.length === 0 ? (
          <p className="text-sm muted">No closed semesters yet.</p>
        ) : (
          <ul className="space-y-2">
            {past.map((s) => (
              <li key={s.semester_id} className="surface-inset flex flex-wrap items-center justify-between gap-3 px-3 py-2 text-sm">
                <span><b>{s.label}</b> <span className="muted">· closed {formatEventDate(s.closed_at.slice(0, 10))} · {s.cleared} of {s.students} cleared</span></span>
                <button type="button" onClick={() => download(s)} className="btn-ghost btn-sm"><FiDownload size={13} /> Clearance list</button>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
