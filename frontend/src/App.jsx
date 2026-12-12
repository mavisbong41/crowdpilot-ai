import { useEffect, useState } from "react";
import Dashboard from "./pages/Dashboard.jsx";
import Planning from "./planning/Planning.jsx";

export default function App() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => setHash(window.location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return import.meta.env.VITE_PLANNING_ONLY === "true" || hash === "#planning" ? <Planning /> : <Dashboard />;
}
