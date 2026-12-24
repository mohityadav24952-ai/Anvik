/* eslint-disable @next/next/no-img-element */
import { MARGDARSHAK_URL } from "@/lib/config";

/** The real home page of MargDarshak. The app has two looks, and the two radio buttons switch between their pictures without any script. */
export function BrowserFrame() {
  return (
    <figure className="browser" aria-label="The home page of MargDarshak">
      <div className="browser-bar">
        <span aria-hidden className="browser-dots"><i /><i /><i /></span>
        <a className="browser-address" href={MARGDARSHAK_URL} target="_blank" rel="noopener noreferrer">{new URL(MARGDARSHAK_URL).host}</a>
        <fieldset className="browser-looks">
          <legend className="sr-only">Look of the app</legend>
          <label><input type="radio" name="look" value="cinematic" defaultChecked />Cinematic</label>
          <label><input type="radio" name="look" value="journal" />Minimalist</label>
        </fieldset>
      </div>
      <div className="browser-screen">
        <img className="look-cinematic" src="/margdarshak/home-cinematic.webp" width={1800} height={1125} alt="MargDarshak in its Cinematic look: a lit map of India with a train and a plane, and the journey form below" />
        <img className="look-journal" src="/margdarshak/home-journal.webp" width={1800} height={1125} loading="lazy" alt="MargDarshak in its Minimalist look: ivory paper, a green journey form and the same map" />
      </div>
    </figure>
  );
}
