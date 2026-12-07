import type { ConnectorActions } from "@/components/v2/app/connectors/actions";

import { changeAction, connectAction, disconnectAction, finishOauthAction, logAction, pullAction, readNowAction, retryAction, sendAction, startOauthAction, testAction } from "./connectors-actions";

/** The server actions of one workspace's connector cards, bound to it (the Connectors page and the Connect page's side panel hand the same set to a card). Only actions cross to the client: no closure. */
export const connectorActionsFor = (tenantId: string): ConnectorActions => ({
  connect: connectAction.bind(null, tenantId),
  change: changeAction.bind(null, tenantId),
  disconnect: disconnectAction.bind(null, tenantId),
  test: testAction.bind(null, tenantId),
  log: logAction.bind(null, tenantId),
  retry: retryAction.bind(null, tenantId),
  pull: pullAction.bind(null, tenantId),
  readNow: readNowAction.bind(null, tenantId),
  send: sendAction.bind(null, tenantId),
  start: startOauthAction.bind(null, tenantId),
  finish: finishOauthAction.bind(null, tenantId),
});
