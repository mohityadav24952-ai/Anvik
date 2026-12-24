/** Change the product name here and in backend/nidanix/settings.py. */
export const NAME = "Nidanix";
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
export const REPO_URL = process.env.NEXT_PUBLIC_REPO_URL ?? "";
