import { readFile } from "node:fs/promises";
import path from "node:path";
import type { AttackReport, Replay, ReplayCard, Report } from "./types";

/** Recorded files that ship with the site. They are written by `python -m nidanix.evals.publish`. */
async function read<T>(name: string): Promise<T> {
  return JSON.parse(await readFile(path.join(process.cwd(), "public", "data", name), "utf8")) as T;
}

export const getReplays = () => read<ReplayCard[]>("replays.json");
export const getReports = () => read<Report[]>("reports.json");
export const getAttackReports = () => read<AttackReport[]>("attacks.json");

export async function getReplay(id: string): Promise<Replay | null> {
  const known = (await getReplays()).some((replay) => replay.id === id);
  return known ? read<Replay>(`${id}.json`) : null;
}
