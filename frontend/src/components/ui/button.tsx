import type { ButtonHTMLAttributes } from 'react'
import { cva } from 'class-variance-authority'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

// Local shadcn/ui-style component: the application owns its markup and styles.
const buttonVariants = cva('button')
export function Button({ className, ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button className={twMerge(clsx(buttonVariants(), className))} {...props} />
}
