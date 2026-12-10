"""Small IO jobs; callbacks execute on the GUI thread through Qt signals."""
from PySide6 import QtCore as C
from .core import AppError

class Task(C.QThread):
    succeeded=C.Signal(object)
    failed=C.Signal(str)
    def __init__(self,work,parent=None):
        super().__init__(parent);self.work=work;self.result=None;self.error=None
    def run(self):
        try:self.result=self.work();self.succeeded.emit(self.result)
        except Exception as e:
            self.error=e.code if isinstance(e,AppError) else 'STAGE'
            self.failed.emit(self.error)
