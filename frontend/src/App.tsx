import { RouterProvider } from 'react-router-dom'
import { AppFrame } from './AppFrame'
import { router } from './browserRouter'

export default function App() {
  return (
    <AppFrame>
      <RouterProvider router={router} />
    </AppFrame>
  )
}
