import BrandWordmark from "@/components/BrandWordmark";

export const dynamic = "force-dynamic";

export default function SignedOut() {
  return (
    <main className="studio-plain">
      <BrandWordmark />
      <h1>Signed out</h1>
      <p>Your session has ended and this browser no longer holds it.</p>
      <p><a className="studio-button" href="/studio/login">Sign in again</a></p>
    </main>
  );
}
