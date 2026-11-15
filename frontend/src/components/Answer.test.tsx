import { renderToStaticMarkup } from "react-dom/server"
import { expect, test } from "vitest"

import { Answer } from "@/components/Answer"

const html = (text: string) => renderToStaticMarkup(<Answer text={text} />)

test("never renders an image, so nothing is fetched from evil.example", () => {
  const out = html("Total ![x](http://evil.example/x.png?leak=secret) [1]")
  expect(out).not.toContain("<img")
  expect(out).not.toContain("evil.example")
})

test("drops raw HTML", () => {
  const out = html(
    '<img src="http://evil.example/a.png"><script>alert(1)</script> ok'
  )
  expect(out).not.toContain("<img")
  expect(out).not.toContain("<script")
  expect(out).toContain("ok")
})

test("keeps http links with noopener and drops javascript: links", () => {
  expect(html("[site](https://example.com)")).toContain(
    'rel="noopener noreferrer"'
  )
  expect(html("[x](javascript:alert(1))")).not.toContain("javascript:")
})

test("turns [n] into a chip and shows a repeated marker once", () => {
  const out = html("The total is £12,300.00.[1]\n[1]")
  expect(out.match(/data-cite="1"/g)).toHaveLength(1)
})

test("renders GFM tables", () => {
  expect(html("| a | b |\n|---|---|\n| 1 | 2 |")).toContain("<table")
})
