import Markdown, { type Components } from "react-markdown"
import remarkGfm from "remark-gfm"

// [n] becomes a link to #cite-n (rendered as a chip below); a repeated marker ([1]\n[1]) shows once.
function linkCitations(text: string) {
  return text.replace(/\[(\d+)\](?:\s*\[\1\])+/g, "[$1]").replace(/\[(\d+)\](?!\()/g, "[$1](#cite-$1)")
}

// Only web links and our citation links survive; anything else (javascript:, data:) gets no href.
const safeUrl = (url: string) => (/^(https?:|#cite-)/i.test(url) ? url : "")

const components: Components = {
  a: ({ href, children }) => {
    if (href?.startsWith("#cite-"))
      return (
        <span
          data-cite={href.slice(6)}
          className="mx-0.5 inline-flex h-4 min-w-4 items-center justify-center rounded bg-muted px-1 align-text-top font-mono text-[10px]"
        >
          {children}
        </span>
      )
    if (!href) return <>{children}</>
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
        {children}
      </a>
    )
  },
}

// Answers come from a model that read untrusted documents: no raw HTML and no images
// (an image URL could carry data out to another server).
export function Answer({ text }: { text: string }) {
  return (
    <div className="flex flex-col gap-2 leading-relaxed [&_code]:font-mono [&_h1,&_h2,&_h3]:font-semibold [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-x-auto [&_table]:w-fit [&_td,&_th]:border [&_td,&_th]:px-2 [&_td,&_th]:py-1 [&_th]:text-left [&_ul]:list-disc [&_ul]:pl-5">
      <Markdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        disallowedElements={["img"]}
        urlTransform={safeUrl}
        components={components}
      >
        {linkCitations(text)}
      </Markdown>
    </div>
  )
}
