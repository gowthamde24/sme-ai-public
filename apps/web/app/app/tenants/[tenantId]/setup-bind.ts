import type { SetupActions } from "@/components/v2/app/setup/types";

import { saveItemAction } from "./catalogue/catalogue-actions";
import { saveSpeaksAction } from "./ai-team/training/speaks-actions";
import { saveBusinessAction } from "./settings/business-actions";
import { askSetupAction } from "./setup-actions";
import { saveTalkTrainingAction } from "./talk-training-actions";
import { saveHoursAction } from "./visits/visits-actions";
import { saveEntryAction } from "./what-you-sell/actions";

/**
 * The saves of the setup, bound to one workspace (the browser never holds the token): every one is a server action that already exists for its own screen (Visits, Catalogue, Settings > Business, What you sell,
 * Voice & tone), plus the one "try it" question. The setup on Today and the guided setup page use the same ones.
 */
export function setupActionsFor(tenantId: string): SetupActions {
  return {
    saveHours: saveHoursAction.bind(null, tenantId),
    saveItem: saveItemAction.bind(null, tenantId),
    saveBusiness: saveBusinessAction.bind(null, tenantId),
    saveEntry: saveEntryAction.bind(null, tenantId) as NonNullable<SetupActions["saveEntry"]>,
    saveTalk: saveTalkTrainingAction.bind(null, tenantId) as NonNullable<SetupActions["saveTalk"]>,
    saveFollowUp: saveSpeaksAction.bind(null, tenantId) as NonNullable<SetupActions["saveFollowUp"]>,
    ask: askSetupAction.bind(null, tenantId) as NonNullable<SetupActions["ask"]>,
  };
}
