import Link from "next/link";

export default function NotFound() {
  return (
    <div className="grid justify-items-start gap-4 py-16">
      <h1 className="text-5xl">This page does not exist</h1>
      <Link className="link" href="/">Go to the recorded runs</Link>
    </div>
  );
}
