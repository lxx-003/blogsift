Building Python tools with a one-shot prompt using uv run and Claude Projects

## Simon Willison’s Weblog

Newsletter

Sponsored by: WorkOS — Auth.md: signup built for agents. [See how it works](https://10xn.link/simon-workos)

### Building Python tools with a one-shot prompt using uv run and Claude Projects

19th December 2024

I’ve written a lot about how I’ve been using Claude to build one-shot HTML+JavaScript applications [via Claude Artifacts](https://simonwillison.net/tags/claude-artifacts/). I recently started using a similar pattern to create one-shot Python utilities, using a custom Claude Project combined with the dependency management capabilities of [uv](https://github.com/astral-sh/uv).

(In LLM jargon a “one-shot” prompt is a prompt that produces the complete desired result on the first attempt. Confusingly it also sometimes means a prompt that includes a single example of the desired output format. Here I’m using the first of those two definitions.)

I’ll start with an example of a tool I built that way.

I had another round of battle with Amazon S3 today trying to figure out why a file in one of my buckets couldn’t be accessed via a public URL.

Out of frustration I prompted Claude with a variant of the following ([full transcript here](https://gist.github.com/simonw/9f69cf35889b0445b80eeed691d44504)):

> I can't access the file at EXAMPLE_S3_URL. Write me a Python CLI tool using Click and boto3 which takes a URL of that form and then uses EVERY single boto3 trick in the book to try and debug why the file is returning a 404

It wrote me [this script](https://github.com/simonw/tools/blob/main/python/debug_s3_access.py), which gave me exactly what I needed. I ran it like this:

uv run debug_s3_access.py \
https://test-public-bucket-simonw.s3.us-east-1.amazonaws.com/0f550b7b28264d7ea2b3d360e3381a95.jpg

You can [see the text output here](https://github.com/simonw/tools/tree/main/python#debug_s3_accesspy).

##### Inline dependencies and uv run

Crucially, I didn’t have to take any extra steps to install any of the dependencies that the script needed. That’s because the script starts with this magic comment:

# /// script
# requires-python = ">=3.12"
# dependencies = [
# "click",
# "boto3",
# "urllib3",
# "rich",
# ///

This is an example of [inline script dependencies](https://docs.astral.sh/uv/guides/scripts/#declaring-script-dependencies), a feature described in [PEP 723](https://peps.python.org/pep-0723/) and implemented by uv run. Running the script causes uv to create a temporary virtual environment with those dependencies installed, a process that takes just a few milliseconds once the uv cache has been populated.

This even works if the script is specified by a URL! Anyone with uv installed can run the following command (provided you trust me not to have replaced the script with something malicious) to debug one of their own S3 buckets:

uv run http://tools.simonwillison.net/python/debug_s3_access.py \

##### Writing these with the help of a Claude Project

The reason I can one-shot scripts like this now is that I’ve set up a [Claude Project](https://www.anthropic.com/news/projects) called “Python app”. Projects can have custom instructions, and I used those to “teach” Claude how to take advantage of inline script dependencies:

> You write Python tools as single files. They always start with this comment: # /// script # requires-python = ">=3.12" # /// These files can include dependencies on libraries such as Click. If they do, those dependencies are included in a list like this one in that same comment (here showing two dependencies): # /// script # requires-python = ">=3.12" # dependencies = [ # "click", # "sqlite-utils", # ] # ///

That’s everything Claude needs to reliably knock out full-featured Python tools as single scripts which can be run directly using whatever dependencies Claude chose to include.

I didn’t suggest that Claude use [rich](https://github.com/Textualize/rich) for the debug_s3_access.py script earlier but it decided to use it anyway!

I’ve only recently started experimenting with this pattern but it seems to work really well. Here’s another example—my prompt was:

> Starlette web app that provides an API where you pass in ?url= and it strips all HTML tags and returns just the text, using beautifulsoup

Here’s [the chat transcript](https://gist.github.com/simonw/08957a1490ebde1ea38b4a8374989cf8) and [the raw code it produced](https://gist.githubusercontent.com/simonw/08957a1490ebde1ea38b4a8374989cf8/raw/143ee24dc65ca109b094b72e8b8c494369e763d6/strip_html.py). You can run that server directly on your machine (it uses port 8000) like this:

uv run https://gist.githubusercontent.com/simonw/08957a1490ebde1ea38b4a8374989cf8/raw/143ee24dc65ca109b094b72e8b8c494369e763d6/strip_html.py

Then visit http://127.0.0.1:8000/?url=https://simonwillison.net/ to see it in action.

##### Custom instructions

The pattern here that’s most interesting to me is using custom instructions or system prompts to show LLMs how to implement new patterns that may not exist in their training data. uv run is less than a year old, but providing just a short example is enough to get the models to write code that takes advantage of its capabilities.

I have a similar set of custom instructions I use for creating single page HTML and JavaScript tools, again running in a Claude Project:

> Never use React in artifacts—always plain HTML and vanilla JavaScript and CSS with minimal dependencies. CSS should be indented with two spaces and should start like this: * { box-sizing: border-box; } Inputs and textareas should be font size 16px. Font should always prefer Helvetica. JavaScript should be two space indents and start like this: // code in here should not be indented at the first level

Most of the tools on my [tools.simonwillison.net](https://tools.simonwillison.net/) site were created using versions of this custom instructions prompt.

Posted 19th December 2024 at 7 am · Follow me on [Mastodon](https://fedi.simonwillison.net/@simon), [Bluesky](https://bsky.app/profile/simonwillison.net), [Twitter](https://twitter.com/simonw) or [subscribe to my newsletter](https://simonwillison.net/about/#subscribe)

### More recent articles

- Three LLM inflection points in twelve months - 24th November 2026

- Ladybird's first alpha release - 23rd November 2026

- Running the full server-side Datasette Python app in the browser with service workers and Pyodide - 17th November 2026

- Locating the source of a mysterious beep with Claude - 9th November 2026

This is Building Python tools with a one-shot prompt using uv run and Claude Projects by Simon Willison, posted on 19th December 2024.

Part of series How I use LLMs and ChatGPT

- Everything I built with Claude Artifacts this week - Oct. 21, 2024, 2:32 p.m.

- Run a prompt to generate and execute jq programs using llm-jq - Oct. 27, 2024, 4:26 a.m.

- Prompts.js - Dec. 7, 2024, 8:35 p.m.

- Building Python tools with a one-shot prompt using uv run and Claude Projects - Dec. 19, 2024, 7 a.m.

- Here's how I use LLMs to help me write code - March 11, 2025, 2:09 p.m.

- Not all AI-assisted programming is vibe coding (but vibe coding rocks) - March 19, 2025, 5:57 p.m.

- AI assisted search-based research actually works now - April 21, 2025, 12:57 p.m.

- … more

amazon-web-services
85

cli
109

python
1,296

s3
65

ai
2,341

prompt-engineering
198

generative-ai
2,079

llms
2,043

ai-assisted-programming
409

claude
330

claude-artifacts
36

uv
104

rich
5

prompt-to-app
39

starlette
13

Next: Gemini 2.0 Flash "Thinking mode"

Previous: Gemini 2.0 Flash: An outstanding multi-modal LLM with a sci-fi streaming mode

#### Monthly briefing

Sponsor me for $10/month and get a curated email digest of the month's most important LLM developments.

Pay me to send you less!

[Sponsor & subscribe](https://github.com/sponsors/simonw/)

- Disclosures

- Colophon

- 2002

- 2003

- 2004

- 2005

- 2006

- 2007

- 2008

- 2009

- 2010

- 2011

- 2012

- 2013

- 2014

- 2015

- 2016

- 2017

- 2018

- 2019

- 2020

- 2021

- 2022

- 2023

- 2024

- 2025

- 2026
