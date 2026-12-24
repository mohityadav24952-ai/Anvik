/* eslint-disable @next/next/no-img-element */
type Stop = { title: string; text: string; image: string; size: [number, number]; alt: string; note: string };

/** Five steps of a real trip in MargDarshak. Every picture is cut from a screen of the app, and each note says where that screen came from. */
const STOPS: Stop[] = [
  { title: "Enter your destination", text: "Choose where you start, where you are going and when. Budget and comfort are optional. You can also describe the trip in a chat.", image: "planner", size: [1300, 621], alt: "The journey form filled in with Delhi to Jaipur", note: "Live site, 24 December 2026" },
  { title: "Discover route options", text: "The planner joins trains, flights, buses and road legs, and drops connections that are too tight. The map shows the order of the stops.", image: "route-map", size: [440, 536], alt: "A map of India with a flight route from Dehradun to Bengaluru", note: "Run on a laptop in Demo Mode, 20 December 2026" },
  { title: "Explore destinations and stays", text: "Twenty places have their own page with well-known sights. Hotel stays can be added at the destination or at a stop on the way.", image: "udaipur", size: [1300, 489], alt: "The Udaipur page with a wide photo of Lake Pichola", note: "Live site, 24 December 2026. Photo: Uri Sittan Tripo, CC BY-SA 3.0" },
  { title: "Compare travel options", text: "Sort by best, price, duration or departure. A label on each option says whether its data is live, cached or estimated.", image: "route-cards", size: [824, 543], alt: "Two flight options side by side with times, prices and a Cached label", note: "Run on a laptop in Demo Mode with cached prices, 20 December 2026" },
  { title: "Continue to booking providers", text: "The app does not sell real tickets. It sends you to the provider's own site, and then you save your booking reference in the journey.", image: "booking", size: [884, 358], alt: "A train booking card with a Book on site label and a saved booking reference", note: "Sample data from the app's own tests" },
];

export function Travels() {
  return (
    <section id="journey" aria-labelledby="journey-title" className="mx-auto max-w-7xl px-4 pt-24 pb-24 sm:px-6 lg:pt-36 lg:pb-32">
      <h2 id="journey-title" className="mx-auto max-w-3xl text-4xl sm:text-6xl lg:text-center">From a place on the map to a booked trip</h2>
      <ol className="travels">
        {STOPS.map((stop, i) => (
          <li key={stop.image} className="travel-stop">
            <span aria-hidden className="milestone">{i + 1}</span>
            <div className="travel-text">
              <h3 className="text-3xl sm:text-4xl">{stop.title}</h3>
              <p className="mt-3 max-w-md text-xl leading-snug text-soft">{stop.text}</p>
            </div>
            <figure className={`print print-${stop.image}`}>
              <img src={`/margdarshak/${stop.image}.webp`} width={stop.size[0]} height={stop.size[1]} loading="lazy" alt={stop.alt} />
              <figcaption>{stop.note}</figcaption>
            </figure>
          </li>
        ))}
      </ol>
    </section>
  );
}
