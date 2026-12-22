import type { SetupActions } from "@/components/v2/app/setup/types";

import { saveItemAction } from "./catalogue/catalogue-actions";
import { patchEmployeeAction } from "./employees/actions";
import { saveBusinessAction } from "./settings/business-actions";
import { askSetupAction } from "./setup-actions";
import { saveHoursAction } from "./visits/visits-actions";
import { saveEntryAction } from "./what-you-sell/actions";

/**
 * The saves of the setup, bound to one workspace (the browser never holds the token): every one is a server action that already exists for its own screen (Visits, Catalogue, Settings > Business, What you sell,
 * the AI employees), plus the one "try it" question. The setup on Today and the guided setup page use the same ones.
 */
export function setupActionsFor(tenantId: string): SetupActions {
  return {
    saveHours: saveHoursAction.bind(null, tenantId),
    saveItem: saveItemAction.bind(null, tenantId),
    saveBusiness: saveBusinessAction.bind(null, tenantId),
    saveEntry: saveEntryAction.bind(null, tenantId) as NonNullable<SetupActions["saveEntry"]>,
    saveNeverSay: patchEmployeeAction.bind(null, tenantId) as NonNullable<SetupActions["saveNeverSay"]>,
    ask: askSetupAction.bind(null, tenantId) as NonNullable<SetupActions["ask"]>,
  };
}
