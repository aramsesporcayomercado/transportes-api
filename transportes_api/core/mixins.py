
from __future__ import annotations


class SerializerPorAccion:
  
    serializer_classes: dict[str, type] = {}

    def get_serializer_class(self) -> type:
        return self.serializer_classes.get(
            self.action,          
            super().get_serializer_class(),  
        )