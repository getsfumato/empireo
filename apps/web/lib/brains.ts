import { notFound } from "next/navigation";
import { cache } from "react";

import { ApiError, apiFetch, type BrainOut, type ProjectOut, type SnapshotOut } from "./api";

/** One API call per request for the brain a layout and its page both need. A 404 from the API is a 404 here. */
export const getBrain = cache(async (owner: string, project: string, brain: string, tag?: string): Promise<BrainOut> => {
  try {
    return await apiFetch<BrainOut>(`/b/${owner}/${project}/${brain}${tag ? `?tag=${encodeURIComponent(tag)}` : ""}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
});

export const getProject = cache(async (owner: string, project: string): Promise<ProjectOut> => {
  try {
    return await apiFetch<ProjectOut>(`/projects/${owner}/${project}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
});

export const getHistory = cache(async (owner: string, project: string, brain: string, limit = 100): Promise<SnapshotOut[]> => {
  return apiFetch<SnapshotOut[]>(`/b/${owner}/${project}/${brain}/history?limit=${limit}`);
});

export const canWrite = (role: ProjectOut["role"]) => role === "owner" || role === "maintainer";
