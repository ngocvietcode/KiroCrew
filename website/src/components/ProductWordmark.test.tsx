import { render, screen } from '@testing-library/react'
import { PRODUCT_NAME, PRODUCT_WORDMARK_ACCENT_FROM } from '../brand'
import { ProductWordmark } from './ProductWordmark'

describe('ProductWordmark', () => {
  it('is announced as the product name and draws it in two tones', () => {
    render(<ProductWordmark className="text-[22px]" />)
    const mark = screen.getByLabelText(PRODUCT_NAME)
    expect(mark.textContent).toBe(PRODUCT_NAME)
    expect(mark.className).toContain('text-[22px]')
    const [lead, accent] = Array.from(mark.children)
    expect(lead.textContent).toBe(PRODUCT_NAME.slice(0, PRODUCT_WORDMARK_ACCENT_FROM))
    expect(accent.textContent).toBe(PRODUCT_NAME.slice(PRODUCT_WORDMARK_ACCENT_FROM))
    expect(accent.className).toContain('text-accent')
  })
})
