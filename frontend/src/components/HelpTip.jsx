import React, { useState } from 'react'

export default function HelpTip({ text }) {
  const [open, setOpen] = useState(false)

  return (
    <span
      className="help-wrap"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        className="help-btn"
        aria-label="Feature info"
        onClick={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setOpen((v) => !v)
        }}
      >
        ?
      </button>
      {open && <span className="help-popover">{text}</span>}
    </span>
  )
}
