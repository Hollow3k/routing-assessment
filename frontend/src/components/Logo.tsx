/** TEN4, trucker radio for "message received". The 4 is a route, drawn in one line to its stop. */
function Logo() {
  return (
    <span className="logo" role="img" aria-label="TEN4">
      <span aria-hidden="true">TEN</span>
      <svg viewBox="0 0 32 32" aria-hidden="true">
        <path d="M18.5 25.5V7L7.5 19H24" />
        <circle cx="25" cy="19" r="3.25" />
      </svg>
    </span>
  )
}

export default Logo
