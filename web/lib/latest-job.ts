import type {Job} from "./types";

/** Newest succeeded job that has a finished video; `id` breaks ties between equal creation times. */
export function latestSucceededJob(jobs: Job[] | undefined): Job | null {
  let latest: Job | null = null;
  for (const job of jobs || []) {
    if (job.status !== "succeeded" || !job.output_file) continue;
    if (!latest || job.created_at > latest.created_at || (job.created_at === latest.created_at && job.id > latest.id)) latest = job;
  }
  return latest;
}
