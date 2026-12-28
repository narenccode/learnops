// The neutral look of a preview frame (design 4.2): plain text on white, nothing from the pages around it.
// The frame takes the pages' content security policy over, which lets this one style block through by its
// SHA-256 (studio/web.py). Change the text here and the hash there; a test fails until both agree.
export const FRAME_CSS =
  "body{font:16px/1.5 system-ui,sans-serif;color:#1f2430;margin:0.75rem}table{border-collapse:collapse}td,th{border:1px solid #c9ced8;padding:0.3rem}img{max-width:100%}";

export const FRAME_STYLE = `<style>${FRAME_CSS}</style>`;
