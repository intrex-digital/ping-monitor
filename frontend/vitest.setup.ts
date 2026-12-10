import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// jsdom does not implement the <dialog> modal methods the app relies on, so tests provide the
// behaviour the component actually uses: set `open` on showModal, clear it on close.
const dialogPrototype = window.HTMLDialogElement.prototype

if (typeof dialogPrototype.showModal !== 'function') {
  dialogPrototype.showModal = function showModal(this: HTMLDialogElement): void {
    this.setAttribute('open', '')
  }

  dialogPrototype.close = function close(this: HTMLDialogElement): void {
    this.removeAttribute('open')
    this.dispatchEvent(new Event('close'))
  }
}

// Unmount anything a test rendered so state cannot leak between tests.
afterEach(() => {
  cleanup()
})
