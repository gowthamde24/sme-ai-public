import Link from "next/link";

/**
 * The background worker has stopped (C1's Release C part 2, #1505: Overview badges.worker_stopped). Shown above every console screen while the API says so,
 * whether or not the alert was acknowledged; the API sends true only to the roles that may see that alert (owner and support), who also see the Alerts page.
 */
export function WorkerStopped() {
  return (
    <div role="alert" data-part="worker-stopped" className="sc-stop">
      <span>Background worker stopped: scheduled calls, messages and follow-ups are waiting until it runs again.</span>
      <Link href="/staff/alerts">See Alerts</Link>
    </div>
  );
}
