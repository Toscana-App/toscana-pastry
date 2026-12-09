import type { ReactNode } from "react";
import { motion, useReducedMotion } from "framer-motion";

interface StepTransitionProps {
  stepKey: string | number;
  children: ReactNode;
}

export function StepTransition({ stepKey, children }: StepTransitionProps) {
  const reduceMotion = useReducedMotion();
  return (
    <motion.div
      key={stepKey}
      initial={reduceMotion ? false : { opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18, ease: "easeOut" }}
    >
      {children}
    </motion.div>
  );
}
