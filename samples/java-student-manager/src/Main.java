package demo;

public class Main {
    public static void main(String[] args) {
        StudentManager manager = new StudentManager();
        manager.addStudent(new Student(101, "Asha Rao", "Data Science"));
        manager.addStudent(new Student(102, "Nikhil Das", "Computer Science"));
        manager.listStudents().forEach(System.out::println);
    }
}
