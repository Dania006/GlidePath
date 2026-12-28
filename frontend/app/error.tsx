"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <>
      <h1>The flight data did not load</h1>
      <p className="lead">The server may be starting up, which can take a minute.</p>
      <p style={{ marginTop: "1rem" }}>
        <button type="button" className="btn main" onClick={reset}>Try again</button>
      </p>
    </>
  );
}
