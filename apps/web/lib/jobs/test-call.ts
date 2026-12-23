import { testCallButtons } from "@/lib/screens/flag";

import type { JobDetail } from "./detail";
import { planChannel, type JobPlan } from "./plan";

/** SERVER ONLY: "Test call to my phone" follows TEST_CALL_BUTTONS like every other test-call button (hidden for launch). Without it a plan or a job page is handed over as one that has no test CALL; a test MESSAGE stays. */
export const planForScreen = (plan: JobPlan): JobPlan => (plan.testAvailable && planChannel(plan) === "call" && !testCallButtons() ? { ...plan, testAvailable: false } : plan);
export const detailForScreen = (detail: JobDetail): JobDetail => (detail.test === "call" && !testCallButtons() ? { ...detail, test: null } : detail);
