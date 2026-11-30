# Wordmark

![The word melt before and after shaping the last stroke of the t into a falling drop](docs/melt.png)

Give your agent an English word and an optional intent. Wordmark edits a letter, a pair of letters, or the space between them so the word hints at what it means. You get one finished logo. The vector workflow delivers a transparent PNG and its editable SVG.

- Codex: `$wordmark melt`
- Claude Code: `/wordmark melt`

For a name with an intended mood, add it in the same request.

## Install

Run this command in the project where you want to use Wordmark:

```sh
npx skills add Mango-Juice/wordmark
```

Choose your agent when prompted. The installer copies the skill files. It does not install the graphics tools.

## What you need to make a logo

- **Editable SVG and transparent PNG.** The bundled tools run in your agent’s environment. They need Python, fontTools, Pillow, HarfBuzz’s `hb-shape`, a local outline font, and one SVG renderer such as macOS `sips`. See the [vector setup guide](skills/wordmark/references/vector.md).
- **PNG with no local graphics setup.** An agent with a built-in image generator can make the logo directly. This route produces a raster image.
- **Neither available.** The design instructions still work, but producing a finished image requires setting up a rendering route. There is no automatic dependency installation or fallback service.

## License

The skill, its tools and the accompanying documentation are distributed under the [MIT License](LICENSE). The README illustration was newly drawn from [IBM Plex Sans KR Bold](https://github.com/google/fonts/tree/5026800714d07231937d92eb4cceabf06e05d74e/ofl/ibmplexsanskr), an [OFL-licensed typeface](https://github.com/google/fonts/blob/5026800714d07231937d92eb4cceabf06e05d74e/ofl/ibmplexsanskr/OFL.txt). Fonts and dependencies retain their own licenses. The local outline and render tools can run offline once their prerequisites are installed. Your agent or optional image generator may send the brief to its model provider.
