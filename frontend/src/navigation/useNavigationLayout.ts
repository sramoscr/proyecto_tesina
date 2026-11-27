// Observa las medidas de referencia incluso cuando sus recursos están ocultos.
import { useLayoutEffect, useRef, useState } from 'react'
import { chooseNavigationLayout } from './layout'

export function useNavigationLayout() {
  const reference = useRef<HTMLDivElement>(null)
  const [layout, setLayout] = useState(() => chooseNavigationLayout(0, 0, {
    full: 0, withoutLogo: 0, withoutCalendar: 0, withoutLinks: 0, navigationOnly: 0,
  }))
  useLayoutEffect(() => {
    const samples = Array.from(reference.current?.children ?? [])
    if (samples.length !== 5) return
    const viewport = window.visualViewport
    function measure() {
      const [full, withoutLogo, withoutCalendar, withoutLinks, navigationOnly] = samples.map(
        sample => sample.getBoundingClientRect().height,
      )
      const width = viewport?.width ?? document.documentElement.clientWidth
      const height = viewport?.height ?? document.documentElement.clientHeight
      const next = chooseNavigationLayout(width, height, { full, withoutLogo, withoutCalendar, withoutLinks, navigationOnly })
      setLayout(current => current.mode === next.mode && current.visibleResources.join() === next.visibleResources.join() ? current : next)
    }
    const observer = new ResizeObserver(measure)
    samples.forEach(sample => observer.observe(sample))
    window.addEventListener('resize', measure)
    viewport?.addEventListener('resize', measure)
    measure()
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', measure)
      viewport?.removeEventListener('resize', measure)
    }
  }, [])
  return { reference, layout }
}
