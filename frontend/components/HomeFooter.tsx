import Link from "next/link";
import BrandWordmark from "@/components/BrandWordmark";

const GROUPS = [
  { title: "Language tools", links: [["Dictionary", "/zomidictionary"], ["Translate", "/zomitranslate"], ["Bible", "/bible"], ["Library", "/library"]] },
  { title: "Reference", links: [["Resources", "/resources"], ["About the Zomi language", "/zomi-language"], ["About", "/about"], ["Learning", "/learning"]] },
  { title: "Account", links: [["Sign in", "/signin"], ["Sign up", "/signup"], ["Workspace & appearance", "/workspace"]] },
] as const;

export default function HomeFooter() {
  return (
    <footer className="sr-footer" role="contentinfo" aria-label="Siamsil footer">
      <div className="sr-footer-inner">
        <div className="sr-footer-grid">
          <div className="sr-footer-brand">
            <Link href="/" aria-label="Siamsil home"><BrandWordmark variant="white" /></Link>
            <p>A digital reference library for the Zomi language and its community.</p>
            <p className="sr-footer-language"><span>ISO 639-3</span> <code>ctd</code> · Tedim Chin</p>
            <p>Sources are identified where available. Unreviewed language material is labelled and source permissions govern its use.</p>
            <Link className="sr-footer-source" href="/resources">Source provenance →</Link>
          </div>
          {GROUPS.map(({ title, links }) => <nav key={title} aria-label={`Footer ${title}`}><h2>{title}</h2><ul>{links.map(([label, href]) => <li key={href}><Link href={href}>{label}</Link></li>)}</ul>{title === "Account" && <p className="sr-footer-account-note">Public accounts are not yet available. Workspace preferences are browser-local.</p>}</nav>)}
        </div>
        <div className="sr-footer-bottom"><p>© {new Date().getUTCFullYear()} Siamsil Technologies.</p><p>Source materials retain their respective rights and attribution.</p></div>
      </div>
    </footer>
  );
}
