// The web-streams build of React's server renderer, the one the pre-rendering uses: it runs
// in Node as in a browser (no Node stream types needed). Its types are those of
// `react-dom/server`, which declares the same function.
declare module 'react-dom/server.browser' {
  export { renderToReadableStream } from 'react-dom/server'
}
