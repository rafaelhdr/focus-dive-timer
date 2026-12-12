
import React from "react";
import { Dialog, DialogTrigger, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogClose } from "@/components/ui/dialog";
import { CircleQuestionMark } from "lucide-react";
import { Button } from "@focusdive/ui";

const IntegrationsInfoDialog: React.FC = () => {
  const [open, setOpen] = React.useState(false);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="ml-2 p-2"
          aria-label="About Integrations"
        >
          <CircleQuestionMark className="w-5 h-5 text-muted-foreground" />
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>About Integrations</DialogTitle>
        </DialogHeader>
        <DialogDescription>
          <p>
            <strong>Slack Integration:</strong> <br />
            When you start a focus session, Focus Dive will automatically set your Slack status to unavailable to help you block distractions.
          </p>
        </DialogDescription>
        <DialogClose asChild>
          <Button variant="secondary" className="mt-4 w-full">Close</Button>
        </DialogClose>
      </DialogContent>
    </Dialog>
  );
};

export default IntegrationsInfoDialog;
