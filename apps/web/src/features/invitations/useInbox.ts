import { useData } from "../../shared/api/client";
import { useFallback } from "../../shared/api/live";
import { incoming } from "./api";

export function useInbox() {
  return useData(incoming, useFallback(20000)).data;
}
