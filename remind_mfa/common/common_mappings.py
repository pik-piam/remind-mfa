from collections.abc import Iterable
from functools import reduce
from typing import ClassVar

import flodym as fd


class Mapping:

    _own_mapping = {}

    def __init__(self):
        all_bases = self.__class__.__bases__
        dicts = [b._own_mapping for b in all_bases if issubclass(b, Mapping) and b != Mapping]
        self.dct = reduce(lambda a, b: a | b, dicts, {}) | self._own_mapping

    def __getitem__(self, key):
        return self.dct.get(key, key)


class CommonDisplayNames(Mapping):

    _own_mapping = {
        # for markdown export
        "name": "Name",
        "letter": "Letter",
        "items": "Items",
        "dim_letters": "Dimensions",
        "from_process_name": "Origin Process",
        "to_process_name": "Destination Process",
        "process_name": "Process",
        "subclass": "Stock Type",
        "lifetime_model_class": "Lifetime Model",
        "PydanticUndefined": "",
        "description": "Description",
    }


class EndUseSectors:
    """Mapping of the end uses of a model to sectors shared by all models.

    Allows comparing end-use resolved results across models and across end-use resolutions.
    Each model defines `end_use_to_sector` in a subclass. Contrary to `Mapping`, unmapped end
    uses raise an error instead of being passed through.
    """

    sectors: ClassVar[tuple[str, ...]] = ("Construction", "Transport", "Machinery", "Products")
    end_use_to_sector: ClassVar[dict[str, str]] = {}
    sector_dim_name: ClassVar[str] = "Sector"
    sector_dim_letter: ClassVar[str] = "Q"

    def sector_of(self, end_use: str) -> str:
        """Sector that an end use belongs to.

        Raises:
            KeyError: If the end use is not mapped.
        """
        if end_use not in self.end_use_to_sector:
            raise KeyError(f"End use '{end_use}' is not mapped to a sector.")
        return self.end_use_to_sector[end_use]

    def check_coverage(self, end_uses: Iterable[str]) -> None:
        """Check that all given end uses are mapped to one of `sectors`.

        Raises:
            ValueError: If end uses are unmapped or mapped to an unknown sector.
        """
        unmapped = [end_use for end_use in end_uses if end_use not in self.end_use_to_sector]
        if unmapped:
            raise ValueError(f"End uses {unmapped} are not mapped to a sector.")
        unknown = set(self.end_use_to_sector.values()) - set(self.sectors)
        if unknown:
            raise ValueError(f"Sectors {sorted(unknown)} are not in {self.sectors}.")

    def aggregate(self, array: fd.FlodymArray, dim_letter: str = "u") -> fd.FlodymArray:
        """Sum an array over its end uses into the sectors.

        Args:
            array: Array with an end-use dimension.
            dim_letter: Letter of the end-use dimension of `array`.

        Returns:
            Array in which the end-use dimension is replaced by the sector dimension.
        """
        end_use_dim = array.dims[dim_letter]
        self.check_coverage(end_use_dim.items)
        sector_dim = fd.Dimension(
            name=self.sector_dim_name, letter=self.sector_dim_letter, items=list(self.sectors)
        )
        mapping = fd.FlodymArray(dims=fd.DimensionSet(dim_list=[end_use_dim, sector_dim]))
        for end_use in end_use_dim.items:
            mapping[{dim_letter: end_use, self.sector_dim_letter: self.sector_of(end_use)}] = 1.0
        return (array * mapping).sum_over(dim_letter)
