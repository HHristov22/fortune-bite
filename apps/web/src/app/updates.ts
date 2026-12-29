import { audioQueries } from "../features/audio/queries";
import { drawQueries } from "../features/draws/queries";
import { eventQueries } from "../features/events/queries";
import { fortuneQueries } from "../features/fortunes/queries";
import { groupQueries } from "../features/groups/queries";
import { historyQueries } from "../features/history/queries";
import { invitationQueries } from "../features/invitations/queries";

export const queryRules = [
  audioQueries,
  drawQueries,
  eventQueries,
  fortuneQueries,
  groupQueries,
  historyQueries,
  invitationQueries,
];
