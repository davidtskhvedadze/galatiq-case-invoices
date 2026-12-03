// Where you are, on every screen and in every state. Each crumb is { label, go }.
// The last crumb is the current place, so it is never a link.
export default function Crumbs({ trail }) {
  return (
    <nav className="crumbs-bar" aria-label="Where you are">
      <ol className="wrap crumbs">
        {trail.map(({ label, go }, index) => (
          <li key={index}>
            {index === trail.length - 1 ? (
              <span aria-current="page">{label}</span>
            ) : go ? (
              <button type="button" className="crumb" onClick={go}>
                {label}
              </button>
            ) : (
              <span>{label}</span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
