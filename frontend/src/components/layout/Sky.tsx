/** Басқару панелінің қозғалатын аспаны: екі қабат бұлт, аңғардағы тұман және ұшып өтетін қағаз ұшақ. */
export function Sky() {
  return (
    <div className="sky-air" aria-hidden="true">
      <i className="sky-clouds far" />
      <i className="sky-clouds near" />
      <i className="sky-mist" />
      <svg viewBox="0 0 1440 520" fill="none" preserveAspectRatio="xMidYMin slice">
        <mask id="sky-trail">
          <path className="sky-route" d={ROUTE} pathLength="100" stroke="#fff" strokeWidth="8" />
        </mask>
        <path d={ROUTE} stroke="#2455cb" strokeOpacity=".55" strokeDasharray="4 7" strokeWidth="1.8" mask="url(#sky-trail)" />
        <g className="sky-plane">
          <g transform="rotate(20) translate(-64 -14) scale(.82)">
            <path d="M0 26 78 2 28 36Z" fill="#548cff" />
            <path d="M28 36 78 2 33 57Z" fill="#122e9c" />
            <path d="M33 57 38 40 78 2Z" fill="#7eaeff" />
            <path d="M38 40 78 2 58 65Z" fill="#2453f6" />
            <path d="M0 26 78 2 28 36" stroke="#ecf7ff" strokeWidth="1.4" />
          </g>
        </g>
      </svg>
    </div>
  );
}
// portal.css ішіндегі offset-path осы жолмен бірдей болуы керек.
const ROUTE = "M-90 470C160 430 270 300 330 190S520 40 720 74S1010 150 1130 104S1390 30 1540 -30";
