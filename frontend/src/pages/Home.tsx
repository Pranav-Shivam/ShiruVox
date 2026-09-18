import { useEffect, useState } from "react";

import { checkHealth } from "../lib/api";

export function Home() {
  const [status, setStatus] = useState<string>("checking...");

  useEffect(() => {
    checkHealth()
      .then((res) => setStatus(res.data.status))
      .catch(() => setStatus("unreachable"));
  }, []);

  return (
    <div className="p-6">
      <h1 className="text-2xl font-semibold text-fg">ShiruVox</h1>
      <p className="mt-2 text-fg-muted">Backend status: {status}</p>
    </div>
  );
}
