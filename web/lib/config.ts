/** Change the product name here and in backend/nidanix/settings.py. */
export const NAME = "Nidanix";
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
export const REPO_URL = process.env.NEXT_PUBLIC_REPO_URL ?? "";

/** MargDarshak is a separate project. Nidanix only links to it and reads its public pages. */
export const MARGDARSHAK_URL = "https://marg-darshak-gamma.vercel.app";
export const MARGDARSHAK_REPO = "https://github.com/mohityadav24952-ai/MargDarshak";
