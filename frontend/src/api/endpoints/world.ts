import { requestJson } from "../http.ts";
import type {
  ButterflyLogItem, DirectorStateResponse, DirectorUpdatePayload, UpcomingForecastItem,
  WorldPulseResponse, WorldTickPayload, WorldTickResponse,
} from "../types/index.ts";

export const worldApi = {
  runWorldPulse: (saveId: number) =>
    requestJson<WorldPulseResponse>(`/api/saves/${saveId}/world-pulse`, {
      method: "POST",
    }),

  getDirectorState: (saveId: number, gmView = false) =>
    requestJson<DirectorStateResponse>(
      `/api/saves/${saveId}/director${gmView ? "?gm_view=true" : ""}`,
    ),

  updateDirectorState: (saveId: number, payload: DirectorUpdatePayload) =>
    requestJson<DirectorStateResponse>(`/api/saves/${saveId}/director`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  runWorldTick: (saveId: number, payload: WorldTickPayload) =>
    requestJson<WorldTickResponse>(`/api/saves/${saveId}/world-tick`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revealForecast: (saveId: number, forecastId: number) =>
    requestJson<UpcomingForecastItem>(`/api/saves/${saveId}/forecasts/${forecastId}/reveal`, {
      method: "POST",
    }),

  revealButterfly: (saveId: number, butterflyId: number) =>
    requestJson<ButterflyLogItem>(`/api/saves/${saveId}/butterflies/${butterflyId}/reveal`, {
      method: "POST",
    }),

  checkDivineWatch: (saveId: number) =>
    requestJson<DirectorStateResponse>(`/api/saves/${saveId}/divine-watch/check`, {
      method: "POST",
    }),

  consolidateDivineWatch: (saveId: number) =>
    requestJson<DirectorStateResponse>(`/api/saves/${saveId}/divine-watch/consolidate`, {
      method: "POST",
    }),

  revealDivineWatchLog: (saveId: number, logId: string) =>
    requestJson<DirectorStateResponse>(
      `/api/saves/${saveId}/divine-watch/logs/${encodeURIComponent(logId)}/reveal`,
      { method: "POST" },
    ),

  deleteDivineWatchLog: (saveId: number, logId: string) =>
    requestJson<DirectorStateResponse>(
      `/api/saves/${saveId}/divine-watch/logs/${encodeURIComponent(logId)}`,
      { method: "DELETE" },
    ),
};
