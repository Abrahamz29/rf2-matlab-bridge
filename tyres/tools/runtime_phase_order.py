"""Validate same-invocation 9ac770 phase barriers, independently of Frida."""


class PhaseOrder:
    def __init__(self):
        self.runtime=None;self.thread=None;self.stack=[];self.stage=0;self.done=False;self.collision=False

    def accept(self,event):
        name=event['phase'];edge=event['edge'];runtime=event['runtime'];thread=event['thread']
        if self.done:raise ValueError('Events after completed invocation')
        if self.runtime is None:
            if (name,edge)!=('caller','enter'):raise ValueError('Caller entry required')
            self.runtime=runtime;self.thread=thread;self.stack=['caller'];return
        if runtime!=self.runtime or thread!=self.thread:raise ValueError('Invocation identity changed')
        if edge=='leave':
            if not self.stack or self.stack[-1]!=name:raise ValueError('Unbalanced phase leave')
            if name=='caller':
                if self.stage!=6:raise ValueError('Caller ended before frame tail')
                self.done=True
            self.stack.pop();return
        if edge!='enter' or self.stack!=['caller']:raise ValueError('Unexpected nested/repeated entry')
        if name=='collision':
            if self.stage!=0 or self.collision:raise ValueError('Late/repeated collision')
            self.collision=True
        elif name=='sector':
            if self.stage>1:raise ValueError('Late thermal sector')
            self.stage=1
        else:
            sequence={'contacts':2,'gas':3,'coupling':4,'frame':5}
            if name not in sequence:raise ValueError('Unknown phase')
            target=sequence[name]
            if (target==2 and self.stage>1) or (target!=2 and self.stage!=target-1):raise ValueError('Phase sequence mismatch')
            self.stage=target
        self.stack.append(name)
        if name=='frame':self.stage=6
