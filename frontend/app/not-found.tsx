import Link from "next/link";

export default function NotFound() {
  return (
    <>
      <h1>There is nothing at this address</h1>
      <p className="lead">The flight may not have been processed yet. <Link href="/">See all flights</Link></p>
    </>
  );
}
