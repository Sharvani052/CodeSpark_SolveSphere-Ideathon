package demo;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

public class StudentManager {
    private final List<Student> students = new ArrayList<>();

    public boolean addStudent(Student student) {
        if (findById(student.getId()).isPresent()) return false;
        students.add(student);
        return true;
    }

    public Optional<Student> findById(int id) {
        return students.stream().filter(student -> student.getId() == id).findFirst();
    }

    public List<Student> listStudents() {
        return new ArrayList<>(students);
    }

    public boolean removeStudent(int id) {
        return students.removeIf(student -> student.getId() == id);
    }
}
