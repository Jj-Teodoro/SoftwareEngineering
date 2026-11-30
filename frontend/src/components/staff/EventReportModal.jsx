import { useEffect, useMemo, useState } from "react";
import { FiDownload, FiLoader, FiPrinter, FiSearch, FiX } from "react-icons/fi";
import Modal from "../common/Modal.jsx";
import { MiniSelect } from "../common/SortControls.jsx";
import { api } from "../../api/client.js";
import { downloadReportXlsx, filterReport, printReport, reportSummary } from "../../utils/eventReport.js";

const STATUSES = ["Completed", "Timed in only", "Absent"];
const NO_FILTERS = { status: "ALL", program: "ALL", year: "ALL", section: "ALL", query: "" };
const unique = (rows, key) => [...new Set(rows.map((r) => r[key]).filter((v) => v !== "" && v != null))].sort((a, b) =>
  String(a).localeCompare(String(b), undefined, { numeric: true }));

// The attendance report of one event (SRS FR-47): filters, a summary and a preview, then Excel
// or a printable PDF of exactly the students that match the filters.
export default function EventReportModal({ event, onClose }) {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [filters, setFilters] = useState(NO_FILTERS);
  const set = (key) => (value) => setFilters((f) => ({ ...f, [key]: value }));

  useEffect(() => {
    let alive = true;
    api.events
      .report(event.id)
      .then((data) => alive && setReport(data))
      .catch((e) => alive && setError(e.message || "Could not load the report."));
    return () => {
      alive = false;
    };
  }, [event.id]);

  const shown = useMemo(() => (report ? filterReport(report, filters) : null), [report, filters]);
  const filtering = JSON.stringify(filters) !== JSON.stringify(NO_FILTERS);

  const excel = async () => {
    setBusy(true);
    try {
      await downloadReportXlsx(shown);
    } catch {
      setError("Could not create the Excel file.");
    } finally {
      setBusy(false);
    }
  };

  const pdf = () => {
    try {
      printReport(shown);
    } catch {
      setError("Could not open the print preview. Try Download Excel instead.");
    }
  };

  const options = (key, label) => [{ value: "ALL", label }, ...unique(report.rows, key).map((v) => ({ value: String(v), label: key === "year_level" ? `Year ${v}` : String(v) }))];

  return (
    <Modal onClose={onClose} maxWidth="max-w-3xl">
      <h2 className="page-title pr-8">Attendance report</h2>
      <p className="mt-1 text-sm muted">{event.title}</p>

      {!report && !error && (
        <p className="mt-6 flex items-center gap-2 text-sm text-white/70">
          <FiLoader className="animate-spin" /> Preparing the report...
        </p>
      )}
      {error && <p className="mt-4 text-sm text-neon-pink">{error}</p>}

      {report && shown && (
        <>
          {report.provisional && (
            <p className="mt-4 rounded-lg border border-yellow-400/30 bg-yellow-500/10 px-3 py-2 text-xs text-yellow-200">
              The event is not closed yet, so this report is marked <b>Provisional</b>. Close the event for the final report.
            </p>
          )}

          {/* filters: the summary, preview and downloads follow them */}
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <div className="relative min-w-[160px] flex-1">
              <FiSearch className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-white/40" size={12} />
              <input
                value={filters.query}
                onChange={(e) => set("query")(e.target.value)}
                placeholder="Search name or student number"
                className="w-full rounded-lg border border-white/10 bg-black/30 py-1.5 pl-7 pr-2 text-xs text-white placeholder:text-white/35 focus:border-gold/60 focus:outline-none"
              />
            </div>
            <MiniSelect label="Status" value={filters.status} onChange={set("status")}
              options={[{ value: "ALL", label: "Any status" }, ...STATUSES.map((s) => ({ value: s, label: s }))]} />
            <MiniSelect label="Program" value={filters.program} onChange={set("program")} options={options("program", "All programs")} />
            <MiniSelect label="Year level" value={filters.year} onChange={set("year")} options={options("year_level", "All years")} />
            <MiniSelect label="Section" value={filters.section} onChange={set("section")} options={options("section", "All sections")} />
            {filtering && (
              <button type="button" onClick={() => setFilters(NO_FILTERS)} className="inline-flex items-center gap-1 text-xs text-white/60 hover:text-white">
                <FiX size={12} /> Clear
              </button>
            )}
          </div>
          {filtering && (
            <p className="mt-2 text-xs muted">
              Showing {shown.rows.length} of {report.rows.length} students · {shown.filter_note}
            </p>
          )}

          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {reportSummary(shown).map(([label, value]) => (
              <div key={label} className="surface-inset p-3">
                <p className="font-mono text-lg font-bold">{value}</p>
                <p className="label mt-1 leading-snug">{label}</p>
              </div>
            ))}
          </div>

          <div className="mt-3 max-h-56 overflow-y-auto rounded-lg border border-white/10">
            {shown.rows.length === 0 ? (
              <p className="p-4 text-center text-sm muted">No students match these filters.</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-[#1c1011] text-white/60">
                  <tr>{["Student", "Section", "Time in", "Time out", "Pts", "Status"].map((h) => <th key={h} className="px-3 py-2 font-mono uppercase tracking-wider">{h}</th>)}</tr>
                </thead>
                <tbody>
                  {shown.rows.map((r) => (
                    <tr key={r.student_id} className="border-t border-white/10">
                      <td className="px-3 py-1.5"><span className="font-semibold">{r.name}</span> <span className="font-mono text-white/45">{r.student_id}</span></td>
                      <td className="px-3 py-1.5 text-white/70">{r.section}</td>
                      <td className="px-3 py-1.5 font-mono">{r.time_in ? new Date(r.time_in).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "—"}</td>
                      <td className="px-3 py-1.5 font-mono">{r.time_out ? new Date(r.time_out).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "—"}</td>
                      <td className="px-3 py-1.5 font-mono">{r.points}</td>
                      <td className={`px-3 py-1.5 font-semibold ${r.status === "Completed" ? "text-green-300" : r.status === "Absent" ? "text-red-300" : "text-yellow-200"}`}>{r.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="mt-5 flex flex-wrap items-center justify-end gap-2">
            {filtering && <span className="mr-auto text-xs muted">Downloads include only the {shown.rows.length} students shown.</span>}
            <button type="button" onClick={pdf} disabled={shown.rows.length === 0} className="btn-ghost">
              <FiPrinter size={14} /> Print / Save as PDF
            </button>
            <button type="button" onClick={excel} disabled={busy || shown.rows.length === 0} className="btn-primary">
              <FiDownload size={14} /> {busy ? "Creating..." : "Download Excel"}
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}
