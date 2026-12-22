import type { ComponentProps } from 'react'

type CheckboxProps = Omit<ComponentProps<'input'>, 'type'> & {
  __id: string
  label: string
}

// Dùng chung cách hiển thị nhãn và điều khiển checkbox.
export default function Checkbox({ __id, label, ...props }: CheckboxProps) {
  return (
    <label __id={__id + '-label'} className="checkbox">
      <input {...props} __id={__id} type="checkbox" />
      {label}
    </label>
  )
}
