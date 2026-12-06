import { createBrowserRouter } from 'react-router-dom'
import { routes } from './router'

/**
 * The browser's router, made once from the route table (`router.tsx`). Apart from the table
 * so that the build's pre-rendering, which runs in Node without a window, can read the
 * routes without making a browser router (`src/prerender`).
 */
export const router = createBrowserRouter(routes)
