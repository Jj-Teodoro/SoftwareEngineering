import { useEffect, useState } from "react";
import { getEventPhase, timeOutOpen, formatClock } from "../utils/events.js";
import { localRecord, recordScan, startScanSync, subscribe } from "../utils/scanQueue.js";

/**
 * Decides a scan on the device, so the result shows at once, and saves it for upload.
 * `records` are the event's attendance records from the server, keyed by student number.
 * The same rules as the server: time in while the event is open, time out from the end time,
 * then "already".
 */
export function useLocalScanner(event, records) {
  const [status, setStatus] = useState({ pending: 0, online: true, rejected: 0 });

  useEffect(() => {
    startScanSync();
    return subscribe(setStatus);
  }, []);

  // the server's record joined with what this device recorded but has not uploaded yet
  const recordOf = (studentId) => {
    const server = records?.[studentId];
    const mine = localRecord(event.id, studentId);
    const timeIn = server?.timeIn || mine?.in || null;
    const timeOut = server?.timeOut || mine?.out || null;
    return timeIn ? { timeIn, timeOut, pending: !server || (!server.timeOut && Boolean(mine?.out)) } : null;
  };

  const scan = (student) => {
    const current = recordOf(student.studentId);
    if (!current) {
      if (getEventPhase(event) !== "today") {
        return { type: "error", message: "Time in is not open for this event." };
      }
      const at = recordScan(event.id, student.studentId, "in");
      return { type: "success", action: "in", student, record: { timeIn: at, timeOut: null } };
    }
    if (!current.timeOut) {
      if (!timeOutOpen(event)) {
        return {
          type: "error",
          message: `${student.name}: Already timed in. Time out opens at ${formatClock(event.endTime)}, when the event ends.`,
        };
      }
      const at = recordScan(event.id, student.studentId, "out");
      return { type: "success", action: "out", student, record: { timeIn: current.timeIn, timeOut: at } };
    }
    return { type: "info", action: "already", student, record: current };
  };

  return { scan, recordOf, status };
}
