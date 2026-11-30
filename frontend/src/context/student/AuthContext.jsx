import { createContext, useContext } from "react";
import { api, login as apiLogin, logout, ADDRESS_OF_PORTAL } from "../../api/client.js";
import { toStudent } from "../../api/mappers.js";

const AuthContext = createContext(null);

// Student accounts are created by an admin with a temporary password, so there
// is no self sign-up. A forgotten password is handled by asking the admin for a
// new temporary one (requestTempPassword). This is the single login page of OASIS: students sign
// in with their student number and staff with their username; staff are then sent to their portal.
export function AuthProvider({ children }) {
  const login = async (identifier, password) => {
    const typed = identifier.trim();
    if (!typed || !password) {
      return { ok: false, message: "Your student number or username and your password are required." };
    }

    try {
      const user = await apiLogin(typed, password, "any");
      if (user.portal !== "user") {
        window.location.assign(ADDRESS_OF_PORTAL[user.portal]);
        return { ok: true, redirect: true };
      }
      return { ok: true, student: toStudent(user) };
    } catch (error) {
      return {
        ok: false,
        message:
          error.status === 401
            ? "Invalid student number, username or password."
            : error.status === 429
              ? error.message // too many wrong passwords: the server says how long to wait
              : "Unable to reach the server.",
      };
    }
  };

  const signOut = async () => logout();

  // Flags the student for the admin, who then gives them a new temporary password.
  const requestTempPassword = async (studentId) => {
    const id = studentId.trim();
    if (!id) return { ok: false, message: "Enter your student number or username." };
    try {
      await api.requestTempPassword(id);
      return { ok: true };
    } catch {
      return { ok: false, message: "Could not send your request. Please try again." };
    }
  };

  return (
    <AuthContext.Provider value={{ login, signOut, requestTempPassword }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
